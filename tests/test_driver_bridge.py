import json
import unittest
from unittest.mock import AsyncMock, patch

from fastapi import HTTPException
from starlette.requests import Request

from app.adapters.django_bridge import driver_request
from app.routers.bridge import _body


class DriverBridgeTests(unittest.IsolatedAsyncioTestCase):
    async def test_parses_driver_form_body_for_identity_check_in_core(self):
        sent = False

        async def receive():
            nonlocal sent
            if sent:
                return {"type": "http.request", "body": b"", "more_body": False}
            sent = True
            return {
                "type": "http.request",
                "body": b"driver_id=1066",
                "more_body": False,
            }

        request = Request(
            {
                "type": "http",
                "method": "POST",
                "path": "/api/driver/trips/88/finish/",
                "headers": [
                    (
                        b"content-type",
                        b"application/x-www-form-urlencoded",
                    )
                ],
                "query_string": b"",
                "server": ("test", 80),
                "client": ("test", 123),
                "scheme": "http",
            },
            receive,
        )

        self.assertEqual(await _body(request), {"driver_id": "1066"})

    async def test_forwards_driver_token_without_rewriting_auth_scheme(self):
        request = AsyncMock(return_value=(200, {"completed": False}))
        with patch(
            "app.adapters.django_bridge.DjangoClient.request",
            request,
        ):
            response = await driver_request(
                "POST",
                "/driver/trips/88/finish/",
                authorization="Token driver-token",
                json={"driver_id": "1066"},
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(json.loads(response.body), {"completed": False})
        request.assert_awaited_once_with(
            "POST",
            "/driver/trips/88/finish/",
            json={"driver_id": "1066"},
            params=None,
            authorization="Token driver-token",
        )

    async def test_rejects_passenger_bearer_on_driver_contract(self):
        with self.assertRaises(HTTPException) as raised:
            await driver_request(
                "POST",
                "/driver/trips/88/confirm-close/",
                authorization="Bearer passenger-token",
            )

        self.assertEqual(raised.exception.status_code, 401)
