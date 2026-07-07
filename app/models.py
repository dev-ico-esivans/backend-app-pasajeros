"""
Tablas NUEVAS del dominio de pasajeros (ownership FastAPI).

`trip_requests` es la extensión funcional del viaje del lado pasajero
(doc de arquitectura §8.1): guarda la solicitud tal como la hizo el usuario
y su relación con el viaje oficial de Django cuando exista
(`django_travel_id` = identificador cruzado solicitud↔viaje).
"""
from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Numeric, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class TripRequest(Base):
    __tablename__ = "passenger_trip_requests"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)

    # Identidad del solicitante (user del ecosistema Django + perfil).
    user_id: Mapped[int] = mapped_column(BigInteger, index=True)
    profile_type: Mapped[str] = mapped_column(String(20))  # INDIVIDUAL | CORPORATE

    origin_address: Mapped[str] = mapped_column(String(255))
    origin_lat: Mapped[float] = mapped_column(Numeric(10, 7))
    origin_lng: Mapped[float] = mapped_column(Numeric(10, 7))
    destination_address: Mapped[str] = mapped_column(String(255))
    destination_lat: Mapped[float] = mapped_column(Numeric(10, 7))
    destination_lng: Mapped[float] = mapped_column(Numeric(10, 7))

    vehicle_type: Mapped[str] = mapped_column(String(40), default="Van")

    # null → inmediato; fecha futura → programado.
    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    # PENDING | SCHEDULED | ASSIGNED | CANCELLED | COMPLETED | EXPIRED
    status: Mapped[str] = mapped_column(String(20), default="PENDING", index=True)

    estimated_fare: Mapped[float | None] = mapped_column(Numeric(12, 2), nullable=True)

    # Identificador cruzado con el viaje oficial (api_drivers_travel.id).
    django_travel_id: Mapped[int | None] = mapped_column(
        BigInteger, nullable=True, index=True
    )

    # Clave de idempotencia generada por la app (doc §5.2).
    idempotency_key: Mapped[str | None] = mapped_column(
        String(64), nullable=True, unique=True
    )

    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )
