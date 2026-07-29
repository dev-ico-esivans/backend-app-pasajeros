"""
Ciclo de vida del viaje del pasajero — SUPERSEDED por la fachada 1:1 (bridge).

Diseño anterior (cuando Django aún no exponía los EP de viaje): esta fachada
guardaba la solicitud en su propia tabla `passenger_trip_requests` y esperaba
el "EP D06" de despacho. Como Django y esta fachada comparten la MISMA base
MySQL, mantener aquí una copia del viaje duplicaba el dato y abría problemas
de sincronización (idempotencia, filas huérfanas, estados que se pisan,
choque de espacios de id).

Ahora Django es dueño del ciclo completo (passengers/services/trip_service.py,
tablas passengers_apptrip / passengers_tripquote sobre la misma BD) y estos
endpoints son fachada 1:1 registrada en app/routers/bridge.py (_AUTHED_ROUTES):

    POST   /api/trips/quote/
    POST   /api/trips/request/
    GET    /api/trips/active/
    GET    /api/trips/{travel_id}/
    POST   /api/trips/{travel_id}/cancel/
    POST   /api/trips/{travel_id}/reschedule/

El `tripId` que ve la App ES el api_drivers_travel.id de Django (sin
traducción). La tabla `passenger_trip_requests` queda en desuso.
"""
