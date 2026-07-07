"""
Backend de Pasajeros Esivans — FastAPI.

Centraliza la lógica del PASAJERO (auth JWT, solicitudes, perfil) actuando
como fachada del core Django, sobre la MISMA base MySQL compartida con la
operación de conductores. Ver Diseño de Arquitectura Tecnológica App
Pasajeros (mayo 2026).
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import get_settings
from app.db import create_owned_tables
from app.routers import auth, bridge, me, trips


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Solo tablas propias del dominio pasajeros; nunca toca las de Django.
    await create_owned_tables()
    yield


app = FastAPI(
    title="Esivans — API de Pasajeros",
    version="0.1.0",
    lifespan=lifespan,
)

settings = get_settings()
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins.split(","),
    allow_methods=["*"],
    allow_headers=["*"],
)

# Prefijo /api: mismas rutas que Django para que la APP cambie solo el host.
# El bridge va antes que trips para que /api/trips/history/ (fachada Django)
# gane sobre /api/trips/{trip_id} (nativo).
app.include_router(auth.router, prefix="/api")
app.include_router(me.router, prefix="/api")
app.include_router(bridge.router, prefix="/api")
app.include_router(trips.router, prefix="/api")


@app.exception_handler(HTTPException)
async def contract_error_format(_: Request, exc: HTTPException) -> JSONResponse:
    """Errores con el formato uniforme del contrato: { "error": {code, message} }."""
    detail = exc.detail
    if isinstance(detail, dict) and "error" in detail:
        body = detail
    else:
        body = {"error": {"code": "ERROR", "message": str(detail)}}
    return JSONResponse(status_code=exc.status_code, content=body)


@app.get("/health", tags=["ops"])
async def health() -> dict:
    return {"status": "ok", "service": "passengers-api"}
