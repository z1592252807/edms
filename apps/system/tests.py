from unittest.mock import patch

from django.test import SimpleTestCase
from django.urls import reverse


class HealthTests(SimpleTestCase):
    def test_liveness_requires_no_dependencies(self):
        response = self.client.get(reverse("system:live"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["service"], "edms")

    def test_readiness_success(self):
        with patch("apps.system.views.check_database"), patch("apps.system.views.check_redis"), patch("apps.system.views.check_storage"):
            response = self.client.get(reverse("system:ready"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["checks"], {"database": "ok", "redis": "ok", "storage": "ok"})

    def test_dependency_failure_returns_503_without_details(self):
        with patch("apps.system.views.check_database"), patch("apps.system.views.check_redis", side_effect=RuntimeError("sensitive-secret")), patch("apps.system.views.check_storage"):
            response = self.client.get(reverse("system:ready"))
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["checks"]["redis"], "unavailable")
        self.assertNotIn("sensitive-secret", response.content.decode())

    def test_health_is_read_only(self):
        self.assertEqual(self.client.post(reverse("system:live")).status_code, 405)
