"""
Puente de sesión FastAPI → Django.

Django es el backend principal (dueño de usuarios, viajes y estados); este
módulo guarda en Redis el par JWT que Django emite al iniciar sesión y lo usa
para llamar a sus endpoints autenticados en nombre del pasajero, renovándolo
solo cuando Django responde 401. FastAPI nunca escribe estados del core: todo
pasa por la API de Django.
"""
import json as jsonlib

from fastapi import HTTPException, status
from fastapi.responses import JSONResponse, Response

from app.adapters.django_client import DjangoClient
from app.config import get_settings
from app.schemas import SessionOut, UserOut
from app.security import (
    CurrentUser,
    create_access_token,
    create_refresh_token,
    get_redis,
)


def _key(profile: str, user_id: int) -> str:
    return f"djsession:{profile}:{user_id}"


async def store_django_session(
    profile: str, user_id: int, access: str, refresh: str
) -> None:
    await get_redis().setex(
        _key(profile, user_id),
        get_settings().refresh_token_days * 86400,
        jsonlib.dumps({"access": access, "refresh": refresh}),
    )


async def load_django_session(profile: str, user_id: int) -> dict | None:
    raw = await get_redis().get(_key(profile, user_id))
    return jsonlib.loads(raw) if raw else None


async def clear_django_session(profile: str, user_id: int) -> None:
    await get_redis().delete(_key(profile, user_id))


async def open_bridge_session(result: dict) -> SessionOut:
    """
    Recibe la sesión normalizada de Django ({accessToken, refreshToken,
    isFirstLogin, user}), guarda el par de Django para el puente y emite el
    par JWT propio que usa la APP contra este backend.
    """
    user = result.get("user") or {}
    user_id = int(user.get("id") or 0)
    profile_type = user.get("profile") or "INDIVIDUAL"
    company = user.get("company") if isinstance(user.get("company"), dict) else None

    await store_django_session(
        profile_type,
        user_id,
        result.get("accessToken", ""),
        result.get("refreshToken", ""),
    )

    access = create_access_token(
        user_id, profile_type, company.get("id") if company else None
    )
    refresh = await create_refresh_token(user_id, profile_type)
    return SessionOut(
        accessToken=access,
        refreshToken=refresh,
        isFirstLogin=bool(result.get("isFirstLogin", False)),
        user=UserOut(
            id=str(user_id),
            fullName=user.get("fullName") or "Pasajero",
            profile=profile_type,
            status=user.get("status") or "ACTIVE",
            company=company,
        ),
    )


def _session_expired() -> HTTPException:
    return HTTPException(
        status.HTTP_401_UNAUTHORIZED,
        detail={
            "error": {
                "code": "SESSION_EXPIRED",
                "message": "La sesión expiró. Inicia sesión de nuevo.",
            }
        },
    )


def _core_unavailable() -> HTTPException:
    return HTTPException(
        status.HTTP_502_BAD_GATEWAY,
        detail={
            "error": {"code": "CORE_UNAVAILABLE", "message": "El core no está disponible."}
        },
    )


def _passthrough(code: int, body: dict) -> Response:
    # 204/304 no admiten body; enviarlo rompe el protocolo (connection reset).
    if code in (204, 304):
        return Response(status_code=code)
    return JSONResponse(status_code=code, content=body)


async def _refresh_django_session(user: CurrentUser, refresh_token: str) -> dict | None:
    code, body = await DjangoClient().request(
        "POST", "/auth/refresh/", json={"refreshToken": refresh_token}
    )
    if code != 200:
        await clear_django_session(user.profile, user.user_id)
        return None
    pair = {
        "access": body.get("accessToken", ""),
        "refresh": body.get("refreshToken", ""),
    }
    await store_django_session(user.profile, user.user_id, pair["access"], pair["refresh"])
    return pair


async def bridge_request(
    user: CurrentUser,
    method: str,
    path: str,
    *,
    json: dict | None = None,
    params: dict | None = None,
    files: dict | None = None,
) -> JSONResponse:
    """
    Llama un endpoint autenticado de Django con la sesión puente del pasajero
    y devuelve status y body tal cual (contrato passthrough 1:1).
    """
    tokens = await load_django_session(user.profile, user.user_id)
    if tokens is None:
        raise _session_expired()

    client = DjangoClient()
    code, body = await client.request(
        method, path, json=json, params=params, token=tokens["access"], files=files
    )
    if code == 401:
        tokens = await _refresh_django_session(user, tokens["refresh"])
        if tokens is None:
            raise _session_expired()
        code, body = await client.request(
            method, path, json=json, params=params, token=tokens["access"], files=files
        )
    if code >= 500:
        raise _core_unavailable()
    return _passthrough(code, body)


async def public_request(
    method: str,
    path: str,
    *,
    json: dict | None = None,
    params: dict | None = None,
) -> JSONResponse:
    """Passthrough de endpoints públicos (AllowAny en Django)."""
    code, body = await DjangoClient().request(method, path, json=json, params=params)
    if code >= 500:
        raise _core_unavailable()
    return _passthrough(code, body)


async def driver_request(
    method: str,
    path: str,
    *,
    authorization: str,
    json: dict | None = None,
    params: dict | None = None,
) -> JSONResponse:
    """Fachada de conductor que preserva el Token DRF hasta el core EOM.

    ``backpasajeros`` controla el contrato público, pero no replica usuarios,
    viajes ni transiciones. Django continúa validando el token del conductor y
    ejecutando la escritura oficial.
    """
    if not authorization.startswith("Token "):
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            detail={
                "error": {
                    "code": "NOT_AUTHENTICATED",
                    "message": "Falta el token del conductor.",
                }
            },
        )
    code, body = await DjangoClient().request(
        method,
        path,
        json=json,
        params=params,
        authorization=authorization,
    )
    if code >= 500:
        raise _core_unavailable()
    return _passthrough(code, body)
