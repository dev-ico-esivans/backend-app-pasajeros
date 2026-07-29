"""
Adapter hacia el core Django (patrón Adapter, doc de arquitectura §4.2).

Django es el dueño de la operación oficial (OTP existente, viajes,
conductores, tracking). FastAPI le delega esas responsabilidades por la red
interna de Docker y traduce las respuestas al contrato de la APP de
pasajeros. Si el protocolo cambia (Redis pub/sub, otra API), solo se toca
este archivo.
"""
import httpx

from app.config import get_settings


class DjangoError(Exception):
    def __init__(self, status_code: int, detail: str, code: str = "DJANGO_ERROR"):
        self.status_code = status_code
        self.detail = detail
        self.code = code
        super().__init__(detail)


class DjangoClient:
    def __init__(self) -> None:
        self._base = get_settings().django_base_url.rstrip("/")

    async def request(
        self,
        method: str,
        path: str,
        *,
        json: dict | None = None,
        params: dict | None = None,
        token: str | None = None,
        authorization: str | None = None,
        files: dict | None = None,
    ) -> tuple[int, dict]:
        """Llamada genérica al core; con token la hace en nombre del pasajero."""
        headers = {}
        if authorization:
            headers["Authorization"] = authorization
        elif token:
            headers["Authorization"] = f"Bearer {token}"
        try:
            async with httpx.AsyncClient(timeout=20) as client:
                response = await client.request(
                    method,
                    f"{self._base}{path}",
                    json=json,
                    params=params,
                    headers=headers,
                    files=files,
                )
        except httpx.HTTPError:
            # Core inalcanzable: los callers tratan >=500 como CORE_UNAVAILABLE.
            return 503, {}
        try:
            body = response.json()
        except ValueError:
            body = {}
        return response.status_code, body

    async def _post(self, path: str, json: dict) -> tuple[int, dict]:
        return await self.request("POST", path, json=json)

    # ------------------------------------------------------------------
    # OTP de pasajeros (endpoints ya construidos en Django/passengers)
    # ------------------------------------------------------------------

    async def request_otp(self, channel: str, value: str) -> dict:
        status, body = await self._post(
            "/auth/request-otp/", {"channel": channel, "value": value}
        )
        if status >= 500:
            raise DjangoError(502, "El core no está disponible.", "CORE_UNAVAILABLE")
        if status != 200:
            raise DjangoError(
                status,
                body.get("detail") or "No fue posible enviar el código.",
                body.get("code", "OTP_REQUEST_FAILED"),
            )
        return body

    async def google_login(self, id_token: str) -> dict:
        """Login con Google: Django valida el ID token y responde la sesión."""
        status, body = await self._post("/auth/google/", {"idToken": id_token})
        if status >= 500:
            raise DjangoError(502, "El core no está disponible.", "CORE_UNAVAILABLE")
        if status != 200:
            raise DjangoError(
                status,
                body.get("detail") or "No fue posible iniciar sesión con Google.",
                body.get("code", "GOOGLE_LOGIN_FAILED"),
            )
        return body

    async def verify_otp(self, channel: str, value: str, code: str) -> dict:
        status, body = await self._post(
            "/auth/verify-otp/", {"channel": channel, "value": value, "code": code}
        )
        if status >= 500:
            raise DjangoError(502, "El core no está disponible.", "CORE_UNAVAILABLE")
        if status != 200:
            raise DjangoError(
                status,
                body.get("detail") or "Código inválido.",
                body.get("code", "OTP_INVALID"),
            )
        return body
