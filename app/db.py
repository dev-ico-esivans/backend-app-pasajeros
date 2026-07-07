"""
Acceso a la base MySQL COMPARTIDA con Django (SQLAlchemy 2 async).

Regla de ownership (doc de arquitectura, sección 8): FastAPI solo crea y
escribe sus tablas nuevas del dominio de pasajeros; las tablas legacy
(api_drivers_*, passengers_*, ...) pertenecen a Django y aquí solo se
leerían mediante consultas explícitas, nunca se migran.
"""
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.config import get_settings


class Base(DeclarativeBase):
    """Metadata SOLO de las tablas nuevas propiedad de FastAPI."""


# Nota: pool_pre_ping está roto con el dialecto aiomysql (TypeError en
# ping(reconnect)); se usa pool_recycle para evitar conexiones muertas.
engine = create_async_engine(get_settings().database_url, pool_recycle=280)

SessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def get_session() -> AsyncSession:
    async with SessionLocal() as session:
        yield session


async def create_owned_tables() -> None:
    """Crea las tablas propias si no existen (entorno local).

    En ambientes superiores esto se reemplaza por migraciones Alembic
    coordinadas; create_all nunca altera tablas existentes de Django.
    """
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
