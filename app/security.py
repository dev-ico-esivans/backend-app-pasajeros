"""
JWT de la experiencia pasajero (access corto + refresh largo con revocación).

El contrato de la APP exige `accessToken` (15-30 min) + `refreshToken`
(~30 días) con revocación en logout. El refresh guarda su `jti` en Redis
con TTL; logout lo borra y el token queda inservible.
"""
import uuid
from datetime import datetime, timedelta, timezone

import jwt
import redis.asyncio as aioredis
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.config import get_settings

_bearer = HTTPBearer(auto_error=False)

_redis: aioredis.Redis | None = None


def get_redis() -> aioredis.Redis:
    global _redis
    if _redis is None:
        _redis = aioredis.from_url(get_settings().redis_url, decode_responses=True)
    return _redis


def _now() -> datetime:
    return datetime.now(timezone.utc)


def create_access_token(user_id: int, profile: str, company_id: int | None) -> str:
    s = get_settings()
    payload = {
        "sub": str(user_id),
        "profile": profile,
        "company_id": company_id,
        "type": "access",
        "iat": _now(),
        "exp": _now() + timedelta(minutes=s.access_token_minutes),
    }
    return jwt.encode(payload, s.jwt_secret, algorithm=s.jwt_algorithm)


async def create_refresh_token(user_id: int, profile: str) -> str:
    s = get_settings()
    jti = uuid.uuid4().hex
    payload = {
        "sub": str(user_id),
        "profile": profile,
        "type": "refresh",
        "jti": jti,
        "iat": _now(),
        "exp": _now() + timedelta(days=s.refresh_token_days),
    }
    # Registro del jti para poder revocar (logout / rotación).
    await get_redis().setex(
        f"refresh:{jti}", timedelta(days=s.refresh_token_days), str(user_id)
    )
    return jwt.encode(payload, s.jwt_secret, algorithm=s.jwt_algorithm)


def _decode(token: str, expected_type: str) -> dict:
    s = get_settings()
    try:
        payload = jwt.decode(token, s.jwt_secret, algorithms=[s.jwt_algorithm])
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            detail={"error": {"code": "TOKEN_EXPIRED", "message": "Token expirado."}},
        )
    except jwt.InvalidTokenError:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            detail={"error": {"code": "TOKEN_INVALID", "message": "Token inválido."}},
        )
    if payload.get("type") != expected_type:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            detail={"error": {"code": "TOKEN_INVALID", "message": "Tipo de token incorrecto."}},
        )
    return payload


async def verify_refresh_token(token: str) -> dict:
    payload = _decode(token, "refresh")
    alive = await get_redis().exists(f"refresh:{payload['jti']}")
    if not alive:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            detail={"error": {"code": "TOKEN_REVOKED", "message": "Sesión revocada."}},
        )
    return payload


async def revoke_refresh_token(token: str) -> None:
    payload = _decode(token, "refresh")
    await get_redis().delete(f"refresh:{payload['jti']}")


class CurrentUser:
    def __init__(self, user_id: int, profile: str, company_id: int | None):
        self.user_id = user_id
        self.profile = profile
        self.company_id = company_id


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> CurrentUser:
    if credentials is None:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            detail={"error": {"code": "NOT_AUTHENTICATED", "message": "Falta el token."}},
        )
    payload = _decode(credentials.credentials, "access")
    return CurrentUser(
        user_id=int(payload["sub"]),
        profile=payload.get("profile", "INDIVIDUAL"),
        company_id=payload.get("company_id"),
    )
