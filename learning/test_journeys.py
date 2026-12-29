"""End-to-end journeys that tie the apps together like a real visit to the site."""

import re
from decimal import Decimal
from html import unescape
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from courses.models import Course, Instructor

from .models import Enrollment, Lesson
from .tests import PrivateMediaMixin

User = get_user_model()
PASSWORD = "TowerLamp-Build-42"
JOURNEY_VIDEO = bytes(range(256)) * 8


def stream_url_from(response) -> str:
    """Pull the signed stream URL out of a rendered lesson page."""
    match = re.search(r'<source src="([^"]+)"', response.content.decode())
    if match is None:
        raise AssertionError("The lesson page did not render a video source.")
    return unescape(match.group(1))


class LearnerJourneyTests(PrivateMediaMixin, TestCase):
    """An anonymous visitor registers, enrolls, and watches a course."""

    def setUp(self):
        super().setUp()
        self.instructor = Instructor.objects.create(
            name="Alex Morgan",
            role="Senior Unreal Engine Developer",
        )
        self.course = self.create_course(
            "Unreal Engine 5 Fundamentals",
            status=Course.Status.PUBLISHED,
        )
        self.draft_course = self.create_course(
            "Packaging and Release",
            status=Course.Status.DRAFT,
        )
        self.first_lesson = self.create_lesson(
            self.course,
            "Block out the room",
            position=1,
        )
        self.second_lesson = self.create_lesson(
            self.course,
            "Light the room",
            position=2,
        )
        self.draft_lesson = self.create_lesson(
            self.course,
            "Bonus draft lesson",
            position=3,
            is_published=False,
        )
        self.draft_course_lesson = self.create_lesson(
            self.draft_course,
            "Package a Windows build",
            position=1,
        )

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

    def create_lesson(self, course, title, position=1, is_published=True):
        lesson = Lesson(
            course=course,
            title=title,
            position=position,
            duration_seconds=95,
            is_published=is_published,
        )
        lesson.video_file.save("clip.mp4", ContentFile(JOURNEY_VIDEO), save=False)
        lesson.save()
        return lesson

    def test_visitor_can_register_enroll_and_watch_every_published_lesson(self):
        # Browse the public pages before signing in.
        home = self.client.get(reverse("core:home"))
        self.assertEqual(home.status_code, 200)
        self.assertContains(home, self.course.title)
        self.assertNotContains(home, self.draft_course.title)

        catalog = self.client.get(reverse("courses:list"))
        self.assertContains(catalog, self.course.title)
        self.assertNotContains(catalog, self.draft_course.title)

        detail = self.client.get(self.course.get_absolute_url())
        self.assertEqual(detail.status_code, 200)
        self.assertContains(detail, "Enroll to unlock all 2 lessons")
        self.assertContains(detail, self.first_lesson.title)
        self.assertNotContains(detail, self.draft_lesson.title)
        self.assertContains(detail, "Sign in to enroll")

        lesson_url = self.first_lesson.get_absolute_url()
        guarded = self.client.get(lesson_url)
        self.assertEqual(guarded.status_code, 302)
        self.assertIn(reverse("accounts:login"), guarded.url)
        self.assertIn("next=", guarded.url)

        # Create an account and return straight to the course page.
        register = self.client.post(
            reverse("accounts:register"),
            {
                "username": "newbuilder",
                "email": "newbuilder@example.com",
                "password1": PASSWORD,
                "password2": PASSWORD,
                "next": self.course.get_absolute_url(),
            },
        )
        self.assertRedirects(register, self.course.get_absolute_url())
        learner = User.objects.get(username="newbuilder")
        self.assertFalse(Enrollment.objects.filter(user=learner).exists())

        signed_in_detail = self.client.get(self.course.get_absolute_url())
        self.assertContains(signed_in_detail, "Enroll in this course")
        self.assertContains(
            signed_in_detail,
            reverse("learning:enroll", args=[self.course.slug]),
        )

        enroll = self.client.post(
            reverse("learning:enroll", args=[self.course.slug])
        )
        self.assertRedirects(enroll, self.course.get_absolute_url())
        self.assertTrue(
            Enrollment.objects.filter(user=learner, course=self.course).exists()
        )

        enrolled_detail = self.client.get(self.course.get_absolute_url())
        self.assertContains(enrolled_detail, "You're enrolled")
        self.assertContains(enrolled_detail, "Start learning")
        self.assertContains(enrolled_detail, self.first_lesson.get_absolute_url())
        self.assertContains(enrolled_detail, self.second_lesson.get_absolute_url())

        # Open the first lesson and stream it with the signed URL from the page.
        first_page = self.client.get(lesson_url)
        self.assertEqual(first_page.status_code, 200)
        self.assertContains(first_page, "Lesson 1 of 2")
        self.assertContains(first_page, self.second_lesson.get_absolute_url())
        self.assertNotContains(first_page, self.draft_lesson.title)
        stream = self.client.get(stream_url_from(first_page))
        self.assertEqual(stream.status_code, 200)
        self.assertEqual(stream["Content-Type"], "video/mp4")
        self.assertEqual(b"".join(stream.streaming_content), JOURNEY_VIDEO)

        # Move to the final lesson through the rendered course order.
        second_page = self.client.get(self.second_lesson.get_absolute_url())
        self.assertEqual(second_page.status_code, 200)
        self.assertContains(second_page, "Lesson 2 of 2")
        self.assertContains(second_page, "Back to course overview")
        second_stream = self.client.get(stream_url_from(second_page))
        self.assertEqual(second_stream.status_code, 200)
        self.assertEqual(b"".join(second_stream.streaming_content), JOURNEY_VIDEO)

        library = self.client.get(reverse("learning:my_courses"))
        self.assertEqual(library.status_code, 200)
        self.assertContains(library, self.course.title)
        self.assertContains(library, "2 lessons")
        self.assertContains(library, self.course.get_absolute_url())
        self.assertContains(library, "Open course")

        # Unpublished material stays hidden even after enrolling.
        self.assertEqual(
            self.client.get(self.draft_lesson.get_absolute_url()).status_code,
            404,
        )
        self.assertEqual(
            self.client.get(self.draft_course.get_absolute_url()).status_code,
            404,
        )
        self.assertEqual(
            self.client.get(
                self.draft_course_lesson.get_absolute_url()
            ).status_code,
            404,
        )

        # Signing out locks the lesson again, and signing back in restores it.
        logout = self.client.post(reverse("accounts:logout"))
        self.assertRedirects(logout, reverse("core:home"))
        locked = self.client.get(lesson_url)
        self.assertEqual(locked.status_code, 302)
        self.assertIn(reverse("accounts:login"), locked.url)

        login = self.client.post(
            reverse("accounts:login"),
            {
                "username": "newbuilder",
                "password": PASSWORD,
                "next": lesson_url,
            },
        )
        self.assertRedirects(login, lesson_url)
        reopened = self.client.get(lesson_url)
        self.assertEqual(reopened.status_code, 200)
        reopened_stream = self.client.get(stream_url_from(reopened))
        self.assertEqual(reopened_stream.status_code, 200)
        self.assertEqual(
            b"".join(reopened_stream.streaming_content),
            JOURNEY_VIDEO,
        )


class AdminPublishingJourneyTests(PrivateMediaMixin, TestCase):
    """An admin creates a course and lesson in the admin, publishes them, and a learner plays them."""

    def setUp(self):
        super().setUp()
        self.admin_user = User.objects.create_superuser(
            username="siteadmin",
            email="admin@example.com",
            password=PASSWORD,
        )
        self.client.force_login(self.admin_user)
        self.instructor = Instructor.objects.create(
            name="Alex Morgan",
            role="Senior Unreal Engine Developer",
        )

    def test_admin_can_create_publish_and_offer_a_lesson_for_playback(self):
        course_response = self.client.post(
            reverse("admin:courses_course_add"),
            {
                "title": "Lighting in Unreal Engine 5",
                "slug": "",
                "instructor": self.instructor.pk,
                "short_description": "Build a flexible light rig for any scene.",
                "description": "A practical lighting course.",
                "price": "39.00",
                "level": Course.Level.INTERMEDIATE,
                "status": Course.Status.DRAFT,
                "_continue": "Save and continue editing",
            },
        )
        self.assertEqual(course_response.status_code, 302)
        course = Course.objects.get(title="Lighting in Unreal Engine 5")
        self.assertEqual(course.slug, "lighting-in-unreal-engine-5")
        self.assertEqual(course.status, Course.Status.DRAFT)
        self.assertEqual(
            course_response.url,
            reverse("admin:courses_course_change", args=[course.pk]),
        )

        lesson_response = self.client.post(
            reverse("admin:learning_lesson_add") + f"?course={course.pk}",
            {
                "course": course.pk,
                "title": "Build a three-light rig",
                "slug": "",
                "summary": "Set up a key, fill, and rim light.",
                "description": "Place each light one at a time and compare.",
                "position": 1,
                "duration_seconds": 95,
                "video_file": SimpleUploadedFile(
                    "light-rig.mp4",
                    JOURNEY_VIDEO,
                    content_type="video/mp4",
                ),
                "is_published": "on",
                "_continue": "Save and continue editing",
            },
        )
        self.assertEqual(lesson_response.status_code, 302)
        lesson = Lesson.objects.get(course=course, title="Build a three-light rig")
        lesson_change_url = (
            reverse("admin:learning_lesson_change", args=[lesson.pk])
            + f"?course={course.pk}"
        )
        self.assertEqual(lesson_response.url, lesson_change_url)
        self.assertEqual(lesson.slug, "build-a-three-light-rig")
        self.assertEqual(lesson.duration_seconds, 95)
        self.assertTrue(lesson.is_published)
        self.assertTrue(lesson.video_file.name.startswith("lessons/"))
        self.assertTrue(lesson.video_file.path.startswith(self.private_dir))
        self.assertEqual(Path(lesson.video_file.path).read_bytes(), JOURNEY_VIDEO)

        # Everything stays private while the course is still a draft.
        self.assertEqual(self.client.get(course.get_absolute_url()).status_code, 404)
        catalog = self.client.get(reverse("courses:list"))
        self.assertNotContains(catalog, course.title)

        publish = self.client.post(
            reverse("admin:courses_course_changelist"),
            {
                "action": "publish_courses",
                "_selected_action": [course.pk],
            },
        )
        self.assertEqual(publish.status_code, 302)
        course.refresh_from_db()
        self.assertEqual(course.status, Course.Status.PUBLISHED)

        # A signed-in learner can now enroll and play the uploaded video.
        self.client.logout()
        learner = User.objects.create_user(
            username="learner",
            email="learner@example.com",
            password=PASSWORD,
        )
        self.client.force_login(learner)

        public_detail = self.client.get(course.get_absolute_url())
        self.assertEqual(public_detail.status_code, 200)
        self.assertContains(public_detail, course.title)
        self.assertContains(public_detail, "Course curriculum")
        self.assertContains(public_detail, lesson.title)

        enroll = self.client.post(reverse("learning:enroll", args=[course.slug]))
        self.assertRedirects(enroll, course.get_absolute_url())

        lesson_page = self.client.get(lesson.get_absolute_url())
        self.assertEqual(lesson_page.status_code, 200)
        self.assertContains(lesson_page, lesson.title)
        stream = self.client.get(stream_url_from(lesson_page))
        self.assertEqual(stream.status_code, 200)
        self.assertEqual(stream["Content-Type"], "video/mp4")
        self.assertEqual(b"".join(stream.streaming_content), JOURNEY_VIDEO)
