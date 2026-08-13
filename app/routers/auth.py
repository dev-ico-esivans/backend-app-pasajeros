"""
Auth de pasajeros: FastAPI delega OTP y Google al core Django, guarda la
sesión puente y emite el par JWT propio. Los errores del core se devuelven
tal cual ({detail, code}) para mantener el contrato 1:1 con Django.
"""
from fastapi import APIRouter, Body, HTTPException
from fastapi.responses import JSONResponse

from app.adapters.django_bridge import (
    clear_django_session,
    load_django_session,
    open_bridge_session,
)
from app.adapters.django_client import DjangoClient, DjangoError
from app.schemas import (
    GoogleAuthIn,
    LogoutOut,
    OtpRequestIn,
    OtpRequestOut,
    OtpVerifyIn,
    RefreshOut,
    SessionOut,
)
from app.security import (
    create_access_token,
    create_refresh_token,
    revoke_refresh_token,
    verify_refresh_token,
)

router = APIRouter(prefix="/auth", tags=["auth"])


def _django_error(exc: DjangoError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.detail, "code": exc.code},
    )


def _missing_refresh_token() -> JSONResponse:
    return JSONResponse(
        status_code=400,
        content={
            "detail": "El campo refreshToken es obligatorio.",
            "code": "invalid_request",
        },
    )


@router.post("/request-otp/", response_model=OtpRequestOut)
async def request_otp(payload: OtpRequestIn):
    client = DjangoClient()
    try:
        result = await client.request_otp(payload.channel, payload.value)
    except DjangoError as exc:
        return _django_error(exc)
    # Passthrough: Django ya responde el contrato completo (incluye el caso
    # bloqueado sent=false/blocked=true).
    return JSONResponse(status_code=200, content=result)


@router.post("/verify-otp/", response_model=SessionOut)
async def verify_otp(payload: OtpVerifyIn):
    client = DjangoClient()
    try:
        result = await client.verify_otp(payload.channel, payload.value, payload.code)
    except DjangoError as exc:
        return _django_error(exc)
    # HU-005 CA5 / HU-008 CA1: número verificado pero sin cuenta aún. No hay
    # sesión que abrir; se propaga {isNewUser, channel, value} tal cual para que
    # la APP arranque el registro con el teléfono ya validado. Se usa
    # JSONResponse para saltar el filtro de response_model=SessionOut.
    if result.get("isNewUser"):
        return JSONResponse(status_code=200, content=result)
    return await open_bridge_session(result)


@router.post("/google/", response_model=SessionOut)
async def google_login(payload: GoogleAuthIn):
    """Login con Google sin OTP: Django valida el ID token y este servicio
    re-emite la sesión. 404 user_not_found → la APP ofrece el registro."""
    client = DjangoClient()
    try:
        result = await client.google_login(payload.idToken)
    except DjangoError as exc:
        return _django_error(exc)
    return await open_bridge_session(result)


@router.post("/refresh/", response_model=RefreshOut)
async def refresh_session(body: dict = Body(default={})):
    token = body.get("refreshToken") if isinstance(body, dict) else None
    if not token:
        return _missing_refresh_token()

    claims = await verify_refresh_token(token)
    user_id = int(claims["sub"])
    profile = claims.get("profile", "INDIVIDUAL")

    # Sin sesión puente viva en el core, renovar solo produce un token que va a
    # dar 401 en cada llamada siguiente: la App entraba en un ciclo de
    # refresh-200 / petición-401 del que no salía ni cerrando sesión (visto el
    # 10/08/2026 al reiniciar cuentas con la App abierta). Mejor cortar aquí
    # para que la App cierre sesión y el usuario vuelva a entrar.
    if not await load_django_session(profile, user_id):
        await revoke_refresh_token(token)
        return JSONResponse(
            status_code=401,
            content={
                "error": {
                    "code": "SESSION_EXPIRED",
                    "message": "La sesión expiró. Vuelve a iniciar sesión.",
                }
            },
        )

    # Rotación: revoca el refresh usado y entrega un par nuevo.
    await revoke_refresh_token(token)
    access = create_access_token(user_id, profile, None)
    refresh = await create_refresh_token(user_id, profile)
    return RefreshOut(accessToken=access, refreshToken=refresh)


@router.post("/logout/", response_model=LogoutOut)
async def logout(body: dict = Body(default={})):
    token = body.get("refreshToken") if isinstance(body, dict) else None
    if not token:
        return _missing_refresh_token()

    # Cierra también la sesión puente en el core (dueño de la sesión oficial),
    # a mejor esfuerzo: el logout local no debe fallar por el core.
    try:
        claims = await verify_refresh_token(token)
    except HTTPException:
        claims = None
    if claims is not None:
        user_id = int(claims["sub"])
        profile = claims.get("profile", "INDIVIDUAL")
        tokens = await load_django_session(profile, user_id)
        if tokens:
            await DjangoClient().request(
                "POST",
                "/auth/logout/",
                json={"refreshToken": tokens["refresh"]},
                token=tokens["access"],
            )
            await clear_django_session(profile, user_id)

    await revoke_refresh_token(token)
    return LogoutOut()
