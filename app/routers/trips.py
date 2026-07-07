"""
Solicitudes de viaje del pasajero (tabla propia `passenger_trip_requests`).

FastAPI registra la solicitud y es el punto de entrada del pasajero; la
creación del viaje OFICIAL y el despacho al conductor son de Django (doc
§3.4). La notificación FastAPI→Django del despacho queda pendiente de que
Esivans exponga D06 (dispatch); mientras tanto la solicitud queda PENDING
y conserva `django_travel_id` como identificador cruzado.

Regla de seguridad del contrato: el perfil BENEFICIARY no solicita viajes
(HTTP 403) — sus servicios se asignan externamente.
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.models import TripRequest
from app.schemas import GeoPoint, TripDetailOut, TripRequestIn, TripRequestOut
from app.security import CurrentUser, get_current_user

router = APIRouter(prefix="/trips", tags=["trips"])


@router.post("/request", response_model=TripRequestOut)
async def request_trip(
    payload: TripRequestIn,
    user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> TripRequestOut:
    if user.profile == "BENEFICIARY":
        raise HTTPException(
            403,
            detail={
                "error": {
                    "code": "PROFILE_NOT_ALLOWED",
                    "message": "El perfil beneficiario no puede solicitar viajes.",
                }
            },
        )

    # Idempotencia (doc §5.2): mismo idempotencyKey → misma solicitud.
    if payload.idempotencyKey:
        existing = await session.scalar(
            select(TripRequest).where(
                TripRequest.idempotency_key == payload.idempotencyKey
            )
        )
        if existing is not None:
            return TripRequestOut(
                tripId=existing.id,
                status=existing.status,
                estimatedFare=existing.estimated_fare,
            )

    trip = TripRequest(
        user_id=user.user_id,
        profile_type=user.profile,
        origin_address=payload.origin.address,
        origin_lat=payload.origin.lat,
        origin_lng=payload.origin.lng,
        destination_address=payload.destination.address,
        destination_lat=payload.destination.lat,
        destination_lng=payload.destination.lng,
        vehicle_type=payload.vehicleType,
        scheduled_at=payload.scheduledAt,
        status="SCHEDULED" if payload.scheduledAt else "PENDING",
        idempotency_key=payload.idempotencyKey,
    )
    session.add(trip)
    await session.commit()
    await session.refresh(trip)

    return TripRequestOut(
        tripId=trip.id, status=trip.status, estimatedFare=trip.estimated_fare
    )


@router.get("/{trip_id}", response_model=TripDetailOut)
async def trip_detail(
    trip_id: int,
    user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> TripDetailOut:
    trip = await session.get(TripRequest, trip_id)
    if trip is None or trip.user_id != user.user_id:
        raise HTTPException(
            404,
            detail={
                "error": {"code": "TRIP_NOT_FOUND", "message": "Viaje no encontrado."}
            },
        )
    return TripDetailOut(
        tripId=trip.id,
        status=trip.status,
        origin=GeoPoint(
            address=trip.origin_address,
            lat=float(trip.origin_lat),
            lng=float(trip.origin_lng),
        ),
        destination=GeoPoint(
            address=trip.destination_address,
            lat=float(trip.destination_lat),
            lng=float(trip.destination_lng),
        ),
        vehicleType=trip.vehicle_type,
        scheduledAt=trip.scheduled_at,
        estimatedFare=trip.estimated_fare,
        djangoTravelId=trip.django_travel_id,
        createdAt=trip.created_at,
    )
