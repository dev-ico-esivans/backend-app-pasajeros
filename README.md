# Backend de Pasajeros Esivans (FastAPI)

Backend de la **experiencia del pasajero** según el Diseño de Arquitectura
Tecnológica (mayo 2026). Centraliza la lógica del pasajero (auth JWT,
solicitudes de viaje, perfil) y actúa como **fachada del core Django**, que
sigue siendo el dueño de la operación oficial (conductores, despacho,
estados, tracking).

## Compuerta de viajes

Las rutas `/trips` no se publican por defecto. La variable
`PASSENGERS_TRIP_BACKEND_MODE` tiene dos modos operativos:

- `disabled` (predeterminado): no publica el ciclo de viaje.
- `core_bridge`: passthrough temporal al módulo aditivo de Django; reservado
  para Docker local o un ambiente aprobado expresamente.

El nombre `sidecar` está reservado para una fase posterior, pero todavía no
tiene implementación operativa. Configurarlo hace fallar el arranque con un
error explícito; nunca levanta una API parcial ni escribe en sus tablas.

El compose local configura `core_bridge`. Un despliegue sin configuración se
mantiene en `disabled`, por lo que no puede escribir viajes en el core por
accidente.

La creación automática de tablas propias también está apagada por defecto;
solo se activa localmente con `PASSENGERS_AUTO_CREATE_OWNED_TABLES=true`.

El inventario de tablas aditivas, la frontera de responsabilidad y la lista
de conexión a la plataforma EOM están documentados en
[`docs/eom-integration-database.md`](docs/eom-integration-database.md).

## Reglas de convivencia con Django

- **Misma base MySQL** que la operación de conductores (`esivans`).
- FastAPI **solo escribe en sus tablas nuevas** (prefijo `passenger_*`);
  las tablas legacy son de Django y no se migran desde aquí.
- El OTP se **delega** a los endpoints ya construidos en Django
  (`/api/auth/request-otp/`, `/api/auth/verify-otp/`); FastAPI emite el par
  JWT `accessToken` + `refreshToken` que exige el contrato de la APP.
- El cierre dinámico de conductores también entra por esta fachada. FastAPI
  conserva el esquema `Token` y Django/EOM valida la identidad y escribe la
  transición oficial; no se duplican usuarios ni viajes.
- Redis compartido, **db 1** (huey de Django usa la 0). Los `jti` de los
  refresh tokens viven ahí para poder revocarlos (logout/rotación).

## Correr en local

Sube con el stack completo del backend (desde `Backesiapp/`):

```bash
docker compose -f docker-compose.local.yml up -d --build
```

- API: http://localhost:8082 · Docs: http://localhost:8082/docs
- Django: http://localhost:8081
- WS seguro de la nueva app:
  `ws://localhost:8081/ws/passenger-app/v1/trips/<id>/tracking/?ticket=...`
- El WebSocket legado `/ws/tracking/travel/<id>/` conserva su contrato.

## Endpoints (v0.1)

| Método | Ruta | Descripción |
|---|---|---|
| POST | `/auth/request-otp` | Delegado a Django; contrato `{channel,value}` |
| POST | `/auth/verify-otp` | Delegado a Django → **JWT access+refresh** |
| POST | `/auth/refresh` | Rotación de refresh token |
| POST | `/auth/logout` | Revoca el refresh token |
| GET | `/me` | Claims del usuario autenticado |
| POST | `/trips/request/` | Solicita viaje mediante `core_bridge` |
| GET | `/trips/scheduled/` | Agenda persistente (solo `core_bridge` por ahora) |
| GET | `/trips/{id}/` | Detalle/estado mediante `core_bridge` |
| POST | `/driver/trips/{id}/cancel/` | Reenvía motivo y observación al cierre trazado de EOM |
| POST | `/driver/trips/{id}/finish/` | Genera y devuelve el voucher dinámico |
| POST | `/driver/trips/{id}/confirm-close/` | Confirma el cierre corporativo después de mostrar el voucher |
| GET | `/health` | Liveness + `tripBackendMode` efectivo |

## Pendiente (siguientes iteraciones)

- Completar el modo `sidecar` con cotización, programación, tarifa, voucher,
  tracking y outbox de notificaciones.
- Definir con el cliente el comando interno que crea un `Travel` individual
  válido sin relajar invariantes de `Client`, `Service` o `PricingCode`.
- Incorporar Alembic; `create_all` se limita al entorno local.
