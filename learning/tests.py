from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from courses.models import Course, Instructor

from .models import Enrollment

User = get_user_model()
PASSWORD = "TowerLamp-Build-42"


class EnrollmentModelTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="learner", password=PASSWORD)
        instructor = Instructor.objects.create(name="Alex Morgan", role="Instructor")
        self.course = Course.objects.create(
            title="Unreal Engine 5 Fundamentals",
            instructor=instructor,
            short_description="Learn the core workflow.",
            description="Full description.",
            price=Decimal("49.00"),
            status=Course.Status.PUBLISHED,
        )

    def test_str_combines_learner_and_course(self):
        enrollment = Enrollment.objects.create(user=self.user, course=self.course)

        self.assertEqual(str(enrollment), "learner in Unreal Engine 5 Fundamentals")

    def test_learner_can_only_enroll_once_in_a_course(self):
        Enrollment.objects.create(user=self.user, course=self.course)

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Enrollment.objects.create(user=self.user, course=self.course)

    def test_deleting_a_learner_removes_their_enrollments(self):
        Enrollment.objects.create(user=self.user, course=self.course)

        self.user.delete()

        self.assertFalse(Enrollment.objects.exists())


class LearningTestBase(TestCase):
    def setUp(self):
        self.learner = User.objects.create_user(username="learner", password=PASSWORD)
        self.other_learner = User.objects.create_user(
            username="otherlearner",
            password=PASSWORD,
        )
        self.instructor = Instructor.objects.create(
            name="Alex Morgan",
            role="Senior Unreal Engine Developer",
        )
        self.published = self.create_course(
            "Unreal Engine 5 Fundamentals",
            status=Course.Status.PUBLISHED,
        )
        self.second_published = self.create_course(
            "Lighting and Atmosphere",
            status=Course.Status.PUBLISHED,
        )
        self.draft = self.create_course("Draft Course", status=Course.Status.DRAFT)

    def create_course(self, title, status=Course.Status.DRAFT):
        return Course.objects.create(
            title=title,
            instructor=self.instructor,
            short_description=f"Short description for {title}.",
            description=f"Full description for {title}.",
            price=Decimal("49.00"),
            level=Course.Level.BEGINNER,
            status=status,
        )


class EnrollViewTests(LearningTestBase):
    def enroll_url(self, course=None):
        return reverse("learning:enroll", args=[(course or self.published).slug])

    def test_anonymous_learner_is_sent_to_login(self):
        response = self.client.post(self.enroll_url())

        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.url.startswith(reverse("accounts:login")))
        self.assertIn("next=", response.url)
        self.assertFalse(Enrollment.objects.exists())

    def test_get_requests_are_not_allowed(self):
        self.client.force_login(self.learner)

        response = self.client.get(self.enroll_url())

        self.assertEqual(response.status_code, 405)
        self.assertFalse(Enrollment.objects.exists())

    def test_post_enrolls_learner_and_returns_to_course(self):
        self.client.force_login(self.learner)

        response = self.client.post(self.enroll_url())

        self.assertRedirects(response, self.published.get_absolute_url())
        self.assertTrue(
            Enrollment.objects.filter(user=self.learner, course=self.published).exists()
        )

    def test_enrolling_twice_keeps_a_single_enrollment(self):
        self.client.force_login(self.learner)

        self.client.post(self.enroll_url())
        response = self.client.post(self.enroll_url(), follow=True)

        self.assertEqual(
            Enrollment.objects.filter(user=self.learner, course=self.published).count(),
            1,
        )
        self.assertContains(response, "You are already enrolled in Unreal Engine 5 Fundamentals.")

    def test_first_enrollment_shows_confirmation_message(self):
        self.client.force_login(self.learner)

        response = self.client.post(self.enroll_url(), follow=True)

        self.assertContains(response, "You are now enrolled in Unreal Engine 5 Fundamentals.")

    def test_draft_course_cannot_be_enrolled_in(self):
        self.client.force_login(self.learner)

        response = self.client.post(self.enroll_url(self.draft))

        self.assertEqual(response.status_code, 404)
        self.assertFalse(Enrollment.objects.exists())

    def test_unknown_course_returns_404(self):
        self.client.force_login(self.learner)

        response = self.client.post(
            reverse("learning:enroll", args=["not-a-real-course"])
        )

        self.assertEqual(response.status_code, 404)


class CourseDetailEnrollmentStateTests(LearningTestBase):
    def test_anonymous_visitor_sees_sign_in_prompt(self):
        response = self.client.get(self.published.get_absolute_url())

        self.assertContains(response, "Sign in to enroll")
        self.assertContains(
            response,
            f'{reverse("accounts:login")}?next={self.published.get_absolute_url()}',
        )
        self.assertContains(response, "Create an account")
        self.assertNotContains(
            response,
            f'action="{reverse("learning:enroll", args=[self.published.slug])}"',
        )

    def test_signed_in_visitor_sees_enroll_form(self):
        self.client.force_login(self.learner)

        response = self.client.get(self.published.get_absolute_url())

        self.assertContains(response, "Enroll in this course")
        self.assertContains(
            response,
            f'action="{reverse("learning:enroll", args=[self.published.slug])}"',
        )
        self.assertNotContains(response, "Sign in to enroll")

    def test_enrolled_learner_sees_enrolled_state(self):
        Enrollment.objects.create(user=self.learner, course=self.published)
        self.client.force_login(self.learner)

        response = self.client.get(self.published.get_absolute_url())

        self.assertContains(response, "You're enrolled")
        self.assertContains(response, reverse("learning:my_courses"))
        self.assertNotContains(
            response,
            f'action="{reverse("learning:enroll", args=[self.published.slug])}"',
        )

    def test_enrollment_in_one_course_does_not_affect_another(self):
        Enrollment.objects.create(user=self.learner, course=self.second_published)
        self.client.force_login(self.learner)

        response = self.client.get(self.published.get_absolute_url())

        self.assertContains(response, "Enroll in this course")
        self.assertNotContains(response, "You're enrolled")

    def test_enrolled_learner_still_cannot_open_a_draft_course(self):
        Enrollment.objects.create(user=self.learner, course=self.draft)
        self.client.force_login(self.learner)

        response = self.client.get(self.draft.get_absolute_url())

        self.assertEqual(response.status_code, 404)


class MyCoursesViewTests(LearningTestBase):
    url = reverse("learning:my_courses")

    def test_anonymous_visitor_is_sent_to_login(self):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.url.startswith(reverse("accounts:login")))

    def test_empty_library_shows_empty_state(self):
        self.client.force_login(self.learner)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "learning/my_courses.html")
        self.assertContains(response, "Your library is empty for now")
        self.assertContains(response, f'href="{reverse("courses:list")}"')
        self.assertNotContains(response, "1 course")

    def test_library_lists_only_the_learners_enrollments(self):
        Enrollment.objects.create(user=self.learner, course=self.published)
        Enrollment.objects.create(user=self.other_learner, course=self.second_published)
        self.client.force_login(self.learner)

        response = self.client.get(self.url)

        self.assertContains(response, self.published.title)
        self.assertContains(response, self.published.get_absolute_url())
        self.assertNotContains(response, self.second_published.title)
        self.assertContains(response, "1 course")

    def test_library_uses_plural_count(self):
        Enrollment.objects.create(user=self.learner, course=self.published)
        Enrollment.objects.create(user=self.learner, course=self.second_published)
        self.client.force_login(self.learner)

        response = self.client.get(self.url)

        self.assertContains(response, "2 courses")

    def test_courses_moved_back_to_draft_are_hidden(self):
        Enrollment.objects.create(user=self.learner, course=self.published)
        self.published.status = Course.Status.DRAFT
        self.published.save(update_fields=["status"])
        self.client.force_login(self.learner)

        response = self.client.get(self.url)

        self.assertNotContains(response, self.published.title)
        self.assertContains(response, "Your library is empty for now")

    def test_library_marks_my_courses_as_current(self):
        self.client.force_login(self.learner)

        response = self.client.get(self.url)

        self.assertContains(
            response,
            'class="site-nav__auth is-active" href="/learning/my-courses/" aria-current="true"',
        )
        self.assertContains(
            response,
            'class="site-actions__link site-actions__link--library is-active" href="/learning/my-courses/" aria-current="true"',
        )
