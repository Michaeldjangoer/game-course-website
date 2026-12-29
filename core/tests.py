from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from courses.models import Course, Instructor


class FoundationViewTests(TestCase):
    def test_health_check_returns_ok(self):
        response = self.client.get(reverse("core:health"))

        self.assertEqual(response.status_code, 200)
        self.assertJSONEqual(response.content, {"status": "ok"})

    def test_health_check_rejects_non_get_requests(self):
        response = self.client.post(reverse("core:health"))

        self.assertEqual(response.status_code, 405)

    def test_unknown_page_uses_the_custom_404_template(self):
        response = self.client.get("/this-page-does-not-exist/")

        self.assertEqual(response.status_code, 404)
        self.assertTemplateUsed(response, "404.html")
        self.assertContains(response, "This page wandered off the map.", status_code=404)
        self.assertContains(
            response,
            f'href="{reverse("courses:list")}"',
            status_code=404,
        )
        self.assertContains(
            response,
            f'href="{reverse("core:home")}"',
            status_code=404,
        )


class HomePageTests(TestCase):
    def setUp(self):
        self.instructor = Instructor.objects.create(
            name="Alex Morgan",
            role="Senior Unreal Engine Developer",
        )

    def create_course(self, title, status=Course.Status.PUBLISHED, **overrides):
        defaults = {
            "title": title,
            "instructor": self.instructor,
            "short_description": f"A short introduction to {title}.",
            "description": f"Everything covered in {title}.",
            "price": Decimal("49.00"),
            "level": Course.Level.BEGINNER,
            "status": status,
        }
        defaults.update(overrides)
        return Course.objects.create(**defaults)

    def test_home_page_renders_brand_and_hero(self):
        response = self.client.get(reverse("core:home"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "core/home.html")
        self.assertContains(response, "Levelcraft")
        self.assertContains(response, "From empty")
        self.assertContains(response, "Browse courses")

    def test_home_page_shows_published_courses_only(self):
        published = self.create_course("Unreal Engine 5 Fundamentals")
        self.create_course("Unpublished Lighting Course", status=Course.Status.DRAFT)

        response = self.client.get(reverse("core:home"))

        self.assertContains(response, published.title)
        self.assertContains(response, published.get_absolute_url())
        self.assertNotContains(response, "Unpublished Lighting Course")

    def test_home_page_limits_featured_courses_to_six(self):
        for index in range(7):
            self.create_course(f"Published Course {index}")

        response = self.client.get(reverse("core:home"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["courses"]), 6)
        self.assertContains(response, "View all courses", count=1)

    def test_home_page_shows_empty_state_without_published_courses(self):
        self.create_course("Still a Draft", status=Course.Status.DRAFT)

        response = self.client.get(reverse("core:home"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "New courses are on their way")
        self.assertNotContains(response, "View all courses")

    def test_home_page_has_no_dead_links(self):
        response = self.client.get(reverse("core:home"))

        self.assertNotContains(response, 'href="#"')
        self.assertContains(response, f'href="{reverse("accounts:login")}"')
        self.assertContains(response, f'href="{reverse("accounts:register")}"')
        self.assertNotContains(response, "Enrollment opens soon")
