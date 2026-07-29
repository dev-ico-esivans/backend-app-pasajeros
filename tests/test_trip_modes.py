import json
import os
import subprocess
import sys
import unittest

from pydantic import ValidationError

from app.config import Settings


_ROUTE_PROBE = """
import json
from app.main import app

routes = sorted(
    (route.path, method)
    for route in app.routes
    for method in (route.methods or set())
)
print(json.dumps(routes))
"""


class TripBackendModeTests(unittest.TestCase):
    def _routes_for(self, mode):
        env = os.environ.copy()
        if mode is None:
            env.pop("PASSENGERS_TRIP_BACKEND_MODE", None)
        else:
            env["PASSENGERS_TRIP_BACKEND_MODE"] = mode
        result = subprocess.run(
            [sys.executable, "-c", _ROUTE_PROBE],
            check=True,
            capture_output=True,
            text=True,
            env=env,
        )
        return {tuple(item) for item in json.loads(result.stdout)}

    def test_disabled_is_the_safe_default_and_has_no_trip_routes(self):
        routes = self._routes_for(None)

        self.assertNotIn(("/api/trips/scheduled/", "GET"), routes)
        self.assertNotIn(("/api/trips/{travel_id}/cancel/", "POST"), routes)
        self.assertNotIn(("/api/trips/{travel_id}/reschedule/", "POST"), routes)

    def test_core_bridge_exposes_scheduled_cancel_and_reschedule_contracts(self):
        routes = self._routes_for("core_bridge")

        self.assertIn(("/api/trips/scheduled/", "GET"), routes)
        self.assertIn(("/api/trips/{travel_id}/cancel/", "POST"), routes)
        self.assertIn(("/api/trips/{travel_id}/reschedule/", "POST"), routes)
        self.assertIn(("/api/trips/{travel_id}/contact-action/", "POST"), routes)
        self.assertIn(("/api/driver/trips/{travel_id}/finish/", "POST"), routes)
        self.assertIn(("/api/driver/trips/{travel_id}/cancel/", "POST"), routes)
        self.assertIn(
            ("/api/driver/trips/{travel_id}/confirm-close/", "POST"),
            routes,
        )

    def test_sidecar_is_rejected_with_an_explicit_configuration_error(self):
        with self.assertRaisesRegex(
            ValidationError,
            "sidecar no está implementado",
        ):
            Settings(trip_backend_mode="sidecar")

    def test_profile_photo_multipart_bridge_is_always_registered(self):
        routes = self._routes_for(None)

        self.assertIn(("/api/profile/individual/photo/", "POST"), routes)

    def test_authenticated_push_device_bridge_is_always_registered(self):
        routes = self._routes_for(None)

        self.assertIn(("/api/notifications/devices/", "POST"), routes)
        self.assertIn(("/api/notifications/devices/", "DELETE"), routes)

    def test_disabled_mode_does_not_expose_driver_core_bridge(self):
        routes = self._routes_for(None)

        self.assertNotIn(
            ("/api/driver/trips/{travel_id}/finish/", "POST"),
            routes,
        )
        self.assertNotIn(
            ("/api/driver/trips/{travel_id}/cancel/", "POST"),
            routes,
        )
        self.assertNotIn(
            ("/api/driver/trips/{travel_id}/confirm-close/", "POST"),
            routes,
        )

    def test_beneficiary_rating_bridge_is_always_registered(self):
        routes = self._routes_for(None)

        self.assertIn(
            ("/api/beneficiary/trips/pending-rating/", "GET"),
            routes,
        )
        self.assertIn(
            ("/api/beneficiary/trips/{travel_id}/rating/", "POST"),
            routes,
        )
        self.assertIn(
            ("/api/beneficiary/trips/{travel_id}/no-show/", "POST"),
            routes,
        )

    def test_account_recovery_public_bridge_routes_are_registered(self):
        routes = self._routes_for(None)

        for path in (
            "/api/auth/recovery/identify/",
            "/api/auth/recovery/request-otp/",
            "/api/auth/recovery/verify-otp/",
            "/api/auth/recovery/complete/",
        ):
            self.assertIn((path, "POST"), routes)


if __name__ == "__main__":
    unittest.main()
