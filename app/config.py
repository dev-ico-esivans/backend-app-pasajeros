"""
Configuración del backend de pasajeros (FastAPI).

Arquitectura (ver Diseño de Arquitectura Tecnológica App Pasajeros):
- FastAPI centraliza la LÓGICA DEL PASAJERO (auth, perfiles, solicitudes,
  historial) y actúa de fachada hacia el core operativo Django.
- Comparte la MISMA base MySQL que Django/conductores; FastAPI solo escribe
  en sus tablas nuevas (trip_requests, ...) — las legacy son de Django.
- Redis compartido para sesiones/refresh tokens (db 1 para no chocar con
  huey que usa db 0).
"""
from functools import lru_cache
from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Entorno
    environment: str = "local"

    # Compuerta de integración de viajes:
    # - disabled: no publica rutas /trips (valor seguro por defecto).
    # - sidecar: nombre reservado, todavía NO implementado; se rechaza al
    #   construir Settings para impedir un arranque parcialmente funcional.
    # - core_bridge: passthrough temporal al módulo aditivo de Django; solo
    #   debe habilitarse en Docker local o un ambiente expresamente aprobado.
    trip_backend_mode: Literal["disabled", "sidecar", "core_bridge"] = "disabled"
    auto_create_owned_tables: bool = False

    @model_validator(mode="after")
    def reject_unimplemented_trip_mode(self):
        if self.trip_backend_mode == "sidecar":
            raise ValueError(
                "PASSENGERS_TRIP_BACKEND_MODE=sidecar no está implementado; "
                "usa disabled o core_bridge en un ambiente aprobado"
            )
        return self

    # MySQL compartida con Django (misma BD del conductor).
    database_url: str = (
        "mysql+aiomysql://esivans:esivans@db:3306/esivans?charset=utf8mb4"
    )

    # Core Django (red interna de docker) — dueño de la operación oficial.
    django_base_url: str = "http://web:8080/api"

    # Redis compartido; db 1 reservada para sesiones/refresh de pasajeros.
    redis_url: str = "redis://redis:6379/1"

    # JWT de la experiencia pasajero.
    jwt_secret: str = "local-dev-secret-cambiar-en-produccion"
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 30
    refresh_token_days: int = 30

    cors_origins: str = "*"

    class Config:
        env_prefix = "PASSENGERS_"


@lru_cache
def get_settings() -> Settings:
    return Settings()
