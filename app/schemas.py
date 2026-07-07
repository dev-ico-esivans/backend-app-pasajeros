"""Contratos de entrada/salida de la API de pasajeros (Pydantic v2)."""
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Auth
# ---------------------------------------------------------------------------

class OtpRequestIn(BaseModel):
    channel: Literal["phone", "email"]
    value: str = Field(min_length=3, max_length=100)


class OtpRequestOut(BaseModel):
    sent: bool
    channel: str
    expiresInSeconds: int = 300
    resendAllowedInSeconds: int = 60
    blocked: bool = False


class OtpVerifyIn(BaseModel):
    channel: Literal["phone", "email"]
    value: str
    code: str = Field(min_length=4, max_length=8)


class GoogleAuthIn(BaseModel):
    idToken: str = Field(min_length=20, max_length=4096)


class UserOut(BaseModel):
    id: str
    fullName: str
    profile: str
    status: str = "ACTIVE"
    company: dict | None = None


class SessionOut(BaseModel):
    accessToken: str
    refreshToken: str
    isFirstLogin: bool = False
    user: UserOut


class RefreshIn(BaseModel):
    refreshToken: str


class RefreshOut(BaseModel):
    accessToken: str
    refreshToken: str


class LogoutOut(BaseModel):
    success: bool = True


# ---------------------------------------------------------------------------
# Viajes
# ---------------------------------------------------------------------------

class GeoPoint(BaseModel):
    address: str = Field(max_length=255)
    lat: float
    lng: float


class TripRequestIn(BaseModel):
    origin: GeoPoint
    destination: GeoPoint
    vehicleType: str = "Van"
    scheduledAt: datetime | None = None
    idempotencyKey: str | None = Field(default=None, max_length=64)


class TripRequestOut(BaseModel):
    tripId: int
    status: str
    estimatedFare: float | None = None


class TripDetailOut(BaseModel):
    tripId: int
    status: str
    origin: GeoPoint
    destination: GeoPoint
    vehicleType: str
    scheduledAt: datetime | None
    estimatedFare: float | None
    djangoTravelId: int | None
    createdAt: datetime
