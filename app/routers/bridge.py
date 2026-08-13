"""
Fachada 1:1 de los endpoints de pasajeros del core Django (colección ICON).

Mismas rutas y mismos contratos que Django, para que la APP apunte a este
backend cambiando solo el host. Django sigue siendo el dueño de usuarios,
viajes y estados: aquí no hay lógica ni escritura, solo el puente de sesión
(app/adapters/django_bridge.py).
"""
import json as jsonlib
from urllib.parse import parse_qs

from fastapi import APIRouter, Depends, File, Request, UploadFile
from fastapi.responses import JSONResponse

from app.adapters.django_bridge import (
    bridge_request,
    driver_request,
    open_bridge_session,
    public_request,
)
from app.config import get_settings
from app.schemas import SessionOut
from app.security import CurrentUser, get_current_user

router = APIRouter(tags=["bridge"])

# (método, ruta) idénticos a passengers/urls.py de Django.
_PUBLIC_ROUTES = [
    ("GET", "/config/operational-params/"),
    ("POST", "/auth/recovery/identify/"),
    ("POST", "/auth/recovery/request-otp/"),
    ("POST", "/auth/recovery/verify-otp/"),
    ("POST", "/auth/recovery/complete/"),
    ("POST", "/identify/"),
    ("POST", "/registration/validate-document/"),
    ("POST", "/search-beneficiary/"),
    ("POST", "/beneficiary/operational-profile/"),
    ("POST", "/corporate/check-email/"),
]

_AUTHED_ROUTES = [
    ("POST", "/notifications/devices/"),
    ("DELETE", "/notifications/devices/"),
    ("GET", "/profile/individual/"),
    ("PATCH", "/profile/individual/"),
    ("POST", "/profile/individual/deactivate/"),
    ("POST", "/profile/individual/confirm-contact-change/"),
    ("GET", "/profile/individual/addresses/"),
    ("POST", "/profile/individual/addresses/"),
    ("PATCH", "/profile/individual/addresses/{address_id}/"),
    ("DELETE", "/profile/individual/addresses/{address_id}/"),
    ("POST", "/registration/beneficiary-profile/"),
    ("GET", "/beneficiary/me/"),
    # Paso 1 de 2 del registro del beneficiario (precarga y corrección).
    ("GET", "/beneficiary/registration-data/"),
    ("PATCH", "/beneficiary/registration-data/"),
    ("POST", "/beneficiary/contact-change/"),
    ("POST", "/beneficiary/confirm-contact-change/"),
    ("GET", "/beneficiary/authorizations/"),
    ("POST", "/beneficiary/trips/{travel_id}/cancel/"),
    ("POST", "/beneficiary/trips/{travel_id}/reschedule/"),
    ("POST", "/beneficiary/trips/{travel_id}/pending-reschedule/"),
    ("POST", "/beneficiary/trips/{travel_id}/no-show/"),
    ("GET", "/beneficiary/trips/pending-rating/"),
    ("POST", "/beneficiary/trips/{travel_id}/rating/"),
    ("GET", "/beneficiary/addresses/"),
    ("POST", "/beneficiary/addresses/"),
    ("PATCH", "/beneficiary/addresses/{address_id}/"),
    ("DELETE", "/beneficiary/addresses/{address_id}/"),
    ("GET", "/beneficiary/trips/history/"),
    # HU-013 CA3: últimas ubicaciones reales del pasajero.
    ("GET", "/places/recent/"),
    ("GET", "/corporate/profile/"),
    ("PATCH", "/corporate/profile/"),
    ("POST", "/corporate/profile/confirm-contact-change/"),
    ("GET", "/corporate/config/"),
    ("GET", "/corporate/addresses/"),
    ("POST", "/corporate/addresses/"),
    ("PATCH", "/corporate/addresses/{address_id}/"),
    ("DELETE", "/corporate/addresses/{address_id}/"),
]

_TRIP_BRIDGE_ROUTES = [
    # Las rutas literales van antes del path param para que ganen en FastAPI.
    ("GET", "/trips/history/"),
    ("GET", "/trips/scheduled/"),
    ("POST", "/trips/quote/"),
    ("POST", "/trips/request/"),
    ("GET", "/trips/active/"),
    ("POST", "/trips/{travel_id}/cancel/"),
    ("POST", "/trips/{travel_id}/reassign/"),
    ("POST", "/trips/{travel_id}/tracking-ticket/"),
    ("POST", "/trips/{travel_id}/contact-action/"),
    ("POST", "/trips/{travel_id}/reschedule/"),
    ("POST", "/trips/{travel_id}/no-show/"),
    ("POST", "/trips/{travel_id}/rating/"),
    ("GET", "/trips/{travel_id}/"),
]

_DRIVER_BRIDGE_ROUTES = [
    ("POST", "/driver/trips/{travel_id}/cancel/"),
    ("POST", "/driver/trips/{travel_id}/finish/"),
    ("POST", "/driver/trips/{travel_id}/confirm-close/"),
]

if get_settings().trip_backend_mode == "core_bridge":
    _AUTHED_ROUTES.extend(_TRIP_BRIDGE_ROUTES)


async def _body(request: Request) -> dict | None:
    raw = await request.body()
    if not raw:
        return None
    try:
        parsed = jsonlib.loads(raw)
    except ValueError:
        if request.headers.get("content-type", "").startswith(
            "application/x-www-form-urlencoded"
        ):
            form = parse_qs(raw.decode("utf-8"), keep_blank_values=True)
            return {key: values[-1] for key, values in form.items()}
        return None
    return parsed if isinstance(parsed, dict) else None


def _django_path(request: Request) -> str:
    # Las rutas son idénticas; solo se quita el prefijo /api del router.
    path = request.url.path
    return path.removeprefix("/api") or "/"


async def _forward_public(request: Request) -> JSONResponse:
    return await public_request(
        request.method,
        _django_path(request),
        json=await _body(request),
        params=dict(request.query_params),
    )


async def _forward_authed(
    request: Request, user: CurrentUser = Depends(get_current_user)
) -> JSONResponse:
    return await bridge_request(
        user,
        request.method,
        _django_path(request),
        json=await _body(request),
        params=dict(request.query_params),
    )


async def _forward_driver(request: Request) -> JSONResponse:
    return await driver_request(
        request.method,
        _django_path(request),
        authorization=request.headers.get("authorization", ""),
        json=await _body(request),
        params=dict(request.query_params),
    )


async def _bridge_photo_upload(
    user: CurrentUser, django_path: str, photo: UploadFile
) -> JSONResponse:
    """Puente multipart; el core autentica, valida y escribe en Firebase."""
    content = await photo.read()
    return await bridge_request(
        user,
        "POST",
        django_path,
        files={
            "photo": (
                photo.filename or "profile.jpg",
                content,
                photo.content_type or "application/octet-stream",
            )
        },
    )


@router.post("/profile/individual/photo/")
async def upload_individual_profile_photo(
    user: CurrentUser = Depends(get_current_user),
    photo: UploadFile = File(...),
) -> JSONResponse:
    return await _bridge_photo_upload(user, "/profile/individual/photo/", photo)


@router.post("/beneficiary/photo/")
async def upload_beneficiary_profile_photo(
    user: CurrentUser = Depends(get_current_user),
    photo: UploadFile = File(...),
) -> JSONResponse:
    return await _bridge_photo_upload(user, "/beneficiary/photo/", photo)


@router.post("/corporate/photo/")
async def upload_corporate_profile_photo(
    user: CurrentUser = Depends(get_current_user),
    photo: UploadFile = File(...),
) -> JSONResponse:
    return await _bridge_photo_upload(user, "/corporate/photo/", photo)


for _method, _path in _PUBLIC_ROUTES:
    router.add_api_route(_path, _forward_public, methods=[_method])

for _method, _path in _AUTHED_ROUTES:
    router.add_api_route(_path, _forward_authed, methods=[_method])

if get_settings().trip_backend_mode == "core_bridge":
    for _method, _path in _DRIVER_BRIDGE_ROUTES:
        router.add_api_route(_path, _forward_driver, methods=[_method])


@router.post("/register/individual/", response_model=SessionOut, status_code=201)
async def register_individual(request: Request) -> SessionOut:
    """
    Alta de individual: Django crea la cuenta y emite su sesión; el puente la
    guarda y responde con el par JWT propio (igual que verify-otp/google).
    """
    response = await public_request(
        "POST", "/register/individual/", json=await _body(request)
    )
    if response.status_code != 201:
        return response
    return await open_bridge_session(jsonlib.loads(response.body))
