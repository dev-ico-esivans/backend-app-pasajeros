# Backend de Pasajeros Esivans (FastAPI)

Backend de la **experiencia del pasajero** según el Diseño de Arquitectura
Tecnológica (mayo 2026). Centraliza la lógica del pasajero (auth JWT,
solicitudes de viaje, perfil) y actúa como **fachada del core Django**, que
sigue siendo el dueño de la operación oficial (conductores, despacho,
estados, tracking).

## Reglas de convivencia con Django

- **Misma base MySQL** que la operación de conductores (`esivans`).
- FastAPI **solo escribe en sus tablas nuevas** (prefijo `passenger_*`);
  las tablas legacy son de Django y no se migran desde aquí.
- El OTP se **delega** a los endpoints ya construidos en Django
  (`/api/auth/request-otp/`, `/api/auth/verify-otp/`); FastAPI emite el par
  JWT `accessToken` + `refreshToken` que exige el contrato de la APP.
- Redis compartido, **db 1** (huey de Django usa la 0). Los `jti` de los
  refresh tokens viven ahí para poder revocarlos (logout/rotación).

## Correr en local

Sube con el stack completo del backend (desde `Backesiapp/`):

```bash
docker compose -f docker-compose.local.yml up -d --build
```

- API: http://localhost:8082 · Docs: http://localhost:8082/docs
- Django: http://localhost:8081 · WS tracking: ws://localhost:8081/ws/tracking/travel/<id>/

## Endpoints (v0.1)

| Método | Ruta | Descripción |
|---|---|---|
| POST | `/auth/request-otp` | Delegado a Django; contrato `{channel,value}` |
| POST | `/auth/verify-otp` | Delegado a Django → **JWT access+refresh** |
| POST | `/auth/refresh` | Rotación de refresh token |
| POST | `/auth/logout` | Revoca el refresh token |
| GET | `/me` | Claims del usuario autenticado |
| POST | `/trips/request` | Crea solicitud (idempotente; BENEFICIARY → 403) |
| GET | `/trips/{id}` | Detalle/estado de la solicitud |
| GET | `/health` | Liveness |

## Pendiente (siguientes iteraciones)

- Notificar a Django el despacho de la solicitud (requiere D06 de Esivans);
  hoy la solicitud queda `PENDING` con `django_travel_id` como identificador
  cruzado por llenar.
- Tarifa estimada (`/pricing` — requiere D09 de Esivans).
- Alembic para migraciones (hoy `create_all` solo en local).
- Login Google, registro individual, direcciones favoritas e historial.
