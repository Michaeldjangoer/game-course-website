from django.test import TestCase
from django.urls import reverse


class FoundationViewTests(TestCase):
    def test_home_page_renders(self):
        response = self.client.get(reverse("core:home"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Game Course Website")

    def test_health_check_returns_ok(self):
        response = self.client.get(reverse("core:health"))

        self.assertEqual(response.status_code, 200)
        self.assertJSONEqual(response.content, {"status": "ok"})

    def test_health_check_rejects_non_get_requests(self):
        response = self.client.post(reverse("core:health"))

        self.assertEqual(response.status_code, 405)
