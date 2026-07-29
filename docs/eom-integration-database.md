# Contrato de integración EOM ↔ Backend de Pasajeros

Última actualización: 2026-07-29.

## Objetivo y frontera de responsabilidad

`backpasajeros` centraliza la API consumida por la APP de Pasajeros. EOM es la
plataforma operativa y la fuente de verdad de:

- empresas, convenios, cartera/saldo y usuarios corporativos;
- viajes, asignación de conductor, estados y tracking;
- catálogo tarifario y cálculo operativo;
- datos maestros de conductores, vehículos y beneficiarios.

La integración no debe crear una segunda tabla de empresas ni una copia
independiente del viaje. En local, `Backesiapp` implementa esos contratos como
un `core_bridge` ejecutable para QA. En producción, EOM puede adoptar las
migraciones Django de referencia o implementar estructuras equivalentes, pero
debe conservar el contrato de API y la trazabilidad descrita aquí.

## Flujo de conexión

```text
APP Pasajeros
    │ HTTPS / JWT
    ▼
backpasajeros (fachada y contrato público)
    │ integración autenticada con EOM
    ▼
EOM (empresas, convenios, viajes, tarifas y operación)
    │
    └── tablas aditivas de auditoría/experiencia, o equivalentes
```

El modo local `PASSENGERS_TRIP_BACKEND_MODE=core_bridge` dirige la fachada a
`Backesiapp`. El valor seguro por defecto es `disabled`; no se debe habilitar
producción hasta que exista una URL interna, autenticación servicio-a-servicio,
timeouts, reintentos idempotentes y monitoreo acordados con EOM.

La APP de Conductores también consume por esta fachada el cierre de viajes
dinámicos. Conserva su autenticación `Token` de conductor y `backpasajeros` la
reenvía sin transformarla al core, que sigue siendo la autoridad de identidad
y transición. La app no debe llamar directamente a EOM para estos endpoints.

## Tablas aditivas introducidas en este lote

Las migraciones de referencia viven en
`Backesiapp/passenger_trip_dispatch/migrations/`. Son aditivas: no alteran
filas de viajes existentes y no requieren backfill.

| Migración | Tabla física | Responsable lógico | Relación con EOM |
| --- | --- | --- | --- |
| `0008_beneficiarytripaction_and_more` | `passengers_beneficiarytripaction` | Auditoría de la experiencia pasajero | `travel_id` y `driver_id` escalares de EOM. |
| `0010_tripfarecalculationtrace` | `passengers_tripfarecalculationtrace` | Auditoría tarifaria | Snapshot ligado al viaje, cotización y tarifa de EOM. |
| `0011_corporate_address` | `passengers_corporateaddress` | Favoritos de la APP | `corporate_id` es el colaborador/usuario corporativo de EOM; no representa una empresa. |
| `0012_trip_rating` | `passengers_triprating` | Satisfacción del servicio | `travel_id`, `driver_id` y `user_id` conservan los vínculos auditables; estrellas, opciones y comentario quedan juntos. |
| `0013_trip_no_show_report` | `passengers_tripnoshowreport` | Operación y seguridad | Una fila por viaje registra actor, parte ausente, ventana aplicada, estados y contador. |
| `0015_driver_trip_cancellation_audit` | `passengers_drivertripcancellationaudit` | Operación e historial del conductor | Conserva actor, motivo, observación, etapa, transición y reasignación aunque EOM libere al conductor del viaje. |
| `0017_operational_wait_policy_version` | `passengers_operationalwaitpolicyversion` | Configuración operativa EOM | Historial append-only del cronómetro por perfil, con actor y motivo del cambio. |

`0009_alter_scheduledtripnotificationoutbox_event_type` no crea tabla; amplía
el catálogo de eventos del outbox existente. `0014` tampoco crea una tabla;
versiona los nuevos tipos de evento push de beneficiarios.

El inventario completo de la cadena `0001`–`0017`, el orden de despliegue y
los comandos de verificación están en
`Backesiapp/docs/database-production-rollout.md`.

## Diccionario: trazabilidad de tarifa

Tabla de referencia: `passengers_tripfarecalculationtrace`.

| Campo | Tipo de referencia | Uso |
| --- | --- | --- |
| `id` | entero PK | Identificador interno de la traza. |
| `travel_id` | entero, indexado | Viaje oficial de EOM. |
| `passenger_trip_id` | entero, indexado | Extensión del viaje de la APP. |
| `quote_id` | entero nullable, indexado | Cotización aceptada, cuando exista. |
| `calculation_type` | `QUOTE` / `FINAL` | Distingue oferta aceptada y liquidación. |
| `algorithm_version` | texto(32) | Versión del algoritmo o integración usada. |
| `fare_rate_id` | entero nullable, indexado | Tarifa/configuración seleccionada en EOM. |
| `inputs` | JSON | Entradas: distancia, duración, fecha, vehículo y contexto. |
| `parameters` | JSON | Parámetros tarifarios vigentes usados en ese cálculo. |
| `adjustments` | JSON | Recargos, descuentos, espera u otros ajustes aplicados. |
| `result` | JSON | Importe, moneda y resultado redondeado. |
| `breakdown` | JSON | Desglose recibido/producido por el motor tarifario. |
| `calculated_at` | fecha-hora | Momento efectivo del cálculo. |
| `created_at`, `updated_at` | fecha-hora | Auditoría técnica de la fila. |

La restricción única `(travel_id, calculation_type)` hace idempotente cada
fase. Un viaje histórico sin traza continúa siendo válido; la API debe
responder sin inventar parámetros ni modificar su tarifa.

### Momento de escritura

1. Al aceptar una cotización y crear el viaje, se conserva una traza `QUOTE`.
2. Al finalizar/liquidar el servicio, se conserva una traza `FINAL`.
3. Los reintentos no reemplazan evidencia ya persistida.
4. Si EOM calcula la tarifa, debe devolver a `backpasajeros` el identificador
   de configuración, versión, entradas, parámetros, ajustes, resultado y
   desglose necesarios para persistir el snapshot.

### Snapshot del voucher corporativo

Al finalizar, el JSON persistente de liquidación conserva `voucherSnapshot`
con identificadores de voucher/viaje/usuario/conductor, tiempos
solicitado-programado-iniciado-finalizado, origen y destino con coordenadas,
tarifa/moneda/tipo de servicio, empresa (id/nombre/NIT) y `isInvoice: false`.

El voucher consultado después debe salir de ese snapshot, no de los datos
maestros actuales de la empresa ni de campos editables del viaje. No se creó
una tabla adicional para este cambio: se usa el JSON versionable ya asociado
al viaje y la traza `FINAL` conserva la misma evidencia. Los viajes anteriores
sin `voucherSnapshot` mantienen una lectura compatible desde el legado.

## Diccionario: acciones de beneficiario

Tabla de referencia: `passengers_beneficiarytripaction`.

| Grupo | Campos |
| --- | --- |
| Enlace | `travel_id`, `document_number`, `driver_id` |
| Acción | `action` (`CANCEL` / `RESCHEDULE`) |
| Evidencia | `reason`, `notes`, `previous_status_id`, `new_status_id` |
| Fechas | `previous_datetime`, `new_datetime`, `created_at` |

EOM debe aceptar el evento junto con la transición del viaje. No se usa el
texto libre de observaciones como única auditoría.

## Diccionario: dirección favorita corporativa

Tabla de referencia: `passengers_corporateaddress`.

| Campo | Uso |
| --- | --- |
| `id` | Identificador de la dirección favorita. |
| `corporate_id` | Identificador externo del colaborador/usuario en EOM. |
| `label` | Nombre visible, por ejemplo Casa u Oficina. |
| `address` | Dirección formateada. |
| `latitude`, `longitude` | Coordenadas opcionales. |

Esta tabla no almacena empresa, convenio, saldo ni cartera. La autorización
de acceso debe resolverse con la identidad corporativa validada por EOM; nunca
se acepta un `corporate_id` arbitrario enviado por el cliente.

## Diccionario: calificación y comentarios

Tabla de referencia: `passengers_triprating`.

| Campo | Uso |
| --- | --- |
| `travel_id` | Viaje finalizado de EOM; es único para impedir duplicados. |
| `user_id` | Usuario autenticado que recibió el servicio. |
| `driver_id` | Conductor que prestó el servicio, cuando existe. |
| `stars` | Valor de 1 a 5 validado por API. |
| `options` | IDs configurables positivos o negativos según las estrellas. |
| `comment` | Texto libre opcional, máximo configurable de 250 en la referencia. |
| `created_at` | Momento de registro de la respuesta. |

Para beneficiarios, el cierre emitido por EOM produce un evento durable
`trip.finished`. `GET /beneficiary/trips/pending-rating/` solo ofrece cierres
dirigidos al usuario que aún no tienen fila; el `POST` de calificación valida
además que el documento del viaje pertenezca a la sesión. Esto evita solicitar
calificaciones de viajes legados y permite que la pantalla se dispare al
sincronizar el cierre del conductor.

## Diccionario: reporte de no-show

Tabla de referencia: `passengers_tripnoshowreport`.

| Campo | Uso |
| --- | --- |
| `travel_id` | Viaje oficial de EOM; único para hacer idempotente el cierre. |
| `reporter_role` | `PASSENGER` o `DRIVER`. |
| `reporter_profile` | `INDIVIDUAL`, `CORPORATE`, `BENEFICIARY` o `DRIVER`. |
| `reporter_id` | Identificador escalar del usuario/conductor que reportó. |
| `reported_role` | Rol de la parte que no se presentó. |
| `reported_id` | Identificador escalar cuando existe: usuario o conductor. |
| `reported_subject_hash` | Clave SHA-256 estable para beneficiarios sin duplicar su documento en claro. |
| `reason_code`, `comment` | Motivo estructurado y nota opcional. |
| `wait_policy_seconds` | Ventana efectiva que autorizó el cierre. |
| `trigger_at`, `reported_at` | Momento habilitado y momento real del reporte. |
| `status_before_id`, `status_after_id` | Transición operativa diferenciada de cancelación voluntaria. |
| `reported_no_show_count` | Consecutivo de no-show de la parte reportada. |

Reglas del contrato:

1. Individual y corporativo: 5 minutos por defecto.
2. Beneficiario: 15 minutos por defecto, tanto cuando reporta al conductor
   como cuando el conductor reporta al beneficiario.
3. La configuración vive en backend/EOM y se versiona por `INDIVIDUAL`,
   `CORPORATE` y `BENEFICIARY`. Las variables
   `PASSENGER_NO_SHOW_DYNAMIC_SECONDS` y
   `PASSENGER_NO_SHOW_BENEFICIARY_SECONDS` son únicamente fallback cuando el
   perfil todavía no tiene una revisión.
4. El cierre emite evento a la contraparte. Cuando el pasajero o beneficiario
   reporta al conductor, también se registra
   `trip.operation_no_show_driver` con audiencia `OPERATIONS`. EOM debe
   consumir esa novedad con `travelId`, `driverId`, `reportId`, `reportedAt`,
   `profile` y `reasonCode`.
5. Los viajes anteriores no requieren fila ni backfill. La ausencia de la
   traza nunca impide consultar su detalle o historial.
6. El worker FCM no consume la audiencia `OPERATIONS`; permanece `RECORDED`
   hasta que el conector de EOM la procese. No contiene direcciones, teléfono,
   correo ni observaciones libres.

Endpoints que debe implementar/mapear EOM:

- `POST /trips/{id}/no-show/` para individual/corporativo;
- `POST /beneficiary/trips/{id}/no-show/` para beneficiario;
- `POST /driver/trips/{id}/no-show/` para conductor.

La identidad y el rol se derivan de la sesión, no se confía en identificadores
de actor enviados por el dispositivo.

## Diccionario: cronómetro parametrizable

Tabla de referencia: `passengers_operationalwaitpolicyversion`.

| Campo | Uso |
| --- | --- |
| `id` | Revisión global autoincremental; la mayor por perfil es la vigente. |
| `service_profile` | `INDIVIDUAL`, `CORPORATE` o `BENEFICIARY`. |
| `wait_seconds` | Duración entre 30 y 86400 segundos. |
| `changed_by_id` | ID escalar del usuario EOM que realizó el cambio. |
| `changed_by_username` | Identidad legible congelada para auditoría. |
| `change_reason` | Justificación obligatoria del cambio. |
| `created_at` | Fecha efectiva de la revisión. |

La tabla es append-only: nunca se actualiza una revisión anterior. Los viajes
existentes no necesitan fila ni backfill y conservan los defaults 300/900
mediante fallback.

Contrato administrativo implementado en `Backesiapp`:

- `GET /api/config/wait-policies/`: devuelve los tres perfiles, valor efectivo,
  fuente (`DATABASE` o `ENV_FALLBACK`) y metadata de la última revisión.
- `PUT /api/config/wait-policies/{profile}/`: agrega una revisión con
  `waitSeconds` y `changeReason`.
- Ambos requieren autenticación EOM con un usuario Django `is_staff`.
- La fachada móvil no publica estas escrituras. El endpoint público
  `GET /api/config/operational-params/` conserva compatibilidad y añade
  `timeouts.noShowByServiceType`.

Al resolver un viaje, EOM y la app deben usar la política correspondiente al
perfil del servicio. El mismo valor se envía al conductor en
`noShowWaitSeconds` y se usa en servidor para autorizar el reporte; no se
acepta un tiempo enviado por el dispositivo.

## Diccionario: cancelación realizada por el conductor

Tabla de referencia: `passengers_drivertripcancellationaudit`.

| Campo | Uso |
| --- | --- |
| `travel_id` | Viaje oficial de EOM. |
| `driver_id` | Conductor autenticado que realizó la cancelación. |
| `reason_code`, `reason_label` | Motivo estructurado y su texto congelado al momento de la acción. |
| `comment` | Observación opcional del conductor. |
| `stage` | `BEFORE_START` o `IN_PROGRESS`, según la fase operativa. |
| `status_before_id`, `status_after_id` | Transición aplicada por EOM. |
| `reassigned` | Indica que el viaje se liberó para asignarse a otro conductor. |
| `cancelled_at`, `created_at` | Fecha efectiva de la acción y auditoría técnica. |

La restricción única `(travel_id, driver_id)` hace idempotente la traza. EOM
debe conservarla aun cuando una cancelación previa al inicio limpie
`Travel.driver_id`; el servicio debe seguir apareciendo en el historial del
conductor que lo canceló con la etiqueta exacta “Cancelado por el conductor”,
el motivo y la observación.

Los viajes existentes no se modifican ni necesitan backfill. Si EOM ya
dispone de una auditoría equivalente puede mapearla, pero debe entregar los
mismos datos al historial y preservar fecha/actor originales en los
reintentos.

## Cierre corporativo con voucher (HU-C11)

El cierre dinámico corporativo es un contrato de dos fases expuesto por
`backpasajeros`:

1. `POST /api/driver/trips/{travel_id}/finish/` calcula y congela la tarifa,
   genera el voucher y responde `completed=false` junto con
   `requiresClosureConfirmation=true`.
2. La APP muestra fecha/hora, origen, destino, tarifa final, tipo Corporativo,
   empresa y la leyenda de documento informativo.
3. Solo después de visualizarlo, el conductor pulsa `Finalizar servicio`.
4. `POST /api/driver/trips/{travel_id}/confirm-close/` registra fecha, hora y
   conductor del cierre, cambia el viaje a Finalizado y responde
   `completed=true`.

Un reintento de la primera fase nunca cierra el viaje: devuelve el mismo
voucher congelado. Si la app se reinicia en estado 10, el feed activo debe
restaurar `voucher` y `requiresClosureConfirmation=true`.

`backpasajeros` valida que el esquema recibido sea `Token` y conserva el
header para que EOM autentique al conductor. No duplica el viaje ni escribe
directamente el estado. En builds productivos de la app,
`PASSENGERS_API_BASE_URL` es obligatorio y debe apuntar a esta fachada; no
existe fallback directo al core.

## Tabla descontinuada de `backpasajeros`

`passenger_trip_requests` perteneció a un prototipo anterior del sidecar.
Quedó fuera del router activo porque duplicaba el viaje oficial y generaba
riesgo de desincronización.

- No se debe crear en un ambiente nuevo.
- No se debe usar como requisito de la integración EOM.
- Si ya existe, primero se confirma que no tenga consumidores ni filas
  pendientes; su eliminación requiere una migración separada, respaldo y
  aprobación explícita.
- `create_all` permanece limitado al entorno local y no sustituye migraciones
  de producción.

## Requisitos mínimos de API para EOM

EOM debe ofrecer a la fachada, con ids idempotentes y estados equivalentes:

- autenticación/identidad de individual, beneficiario y corporativo;
- lectura de empresa, convenio, saldo/cartera y restricciones del corporativo;
- cotización con parámetros auditables;
- creación, consulta, cancelación y reprogramación de viaje;
- historial que incluya actor, motivo y comentario de cancelación;
- reporte de no-show con ventana parametrizable, cierre diferenciado,
  trazabilidad, contador, notificación a la contraparte y evento operativo
  durable cuando el ausente es el conductor;
- asignación y liberación de conductor;
- transiciones operativas y tracking;
- emisión/consumo de eventos para notificar a conductor y pasajero.

Los nombres internos de tablas de EOM pueden diferir. Lo obligatorio es que
los identificadores, invariantes, idempotencia y datos auditables del contrato
sean equivalentes.

## Lista de salida a producción

1. EOM confirma el mapeo de cada endpoint y campo de este documento.
2. Se revisa el plan de migración equivalente y un respaldo recuperable.
3. Se aplican migraciones aditivas antes de habilitar la fachada.
4. Se prueban viajes nuevos y viajes históricos sin filas aditivas.
5. Se valida cotización `QUOTE` y liquidación `FINAL` con snapshots completos.
6. Se prueba cancelación y reprogramación con eventos al conductor.
7. Se prueban los tres endpoints de no-show, incluyendo ventanas 5/15,
   idempotencia, historial y viajes legados sin extensión móvil.
8. Se crean revisiones administrativas por los tres perfiles y se comprueba
   actor, motivo, fallback y propagación de `noShowWaitSeconds`.
9. Se prueba cancelación del conductor antes y durante el viaje, incluyendo
   idempotencia, motivo/observación en historial y liberación para reasignar.
10. Se habilita el modo EOM en `backpasajeros` solo después del smoke test.
