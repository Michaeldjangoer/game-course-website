import os
import re
import tempfile
from decimal import Decimal
from html import unescape
from types import SimpleNamespace
from urllib.parse import unquote, urlencode

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, transaction
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from courses.models import Course, Instructor

from .models import Enrollment, Lesson, lesson_video_upload_to
from .streaming import (
    RangeNotSatisfiable,
    make_stream_token,
    parse_byte_range,
    read_stream_token,
    video_content_type,
)
from .templatetags.learning_tags import duration_display

User = get_user_model()
PASSWORD = "TowerLamp-Build-42"
SAMPLE_VIDEO = bytes(range(100))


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


class PrivateMediaMixin:
    """Point private lesson media at a throwaway directory for one test."""

    def setUp(self):
        super().setUp()
        self._private_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self._private_dir.cleanup)
        override = override_settings(PRIVATE_MEDIA_ROOT=self._private_dir.name)
        override.enable()
        self.addCleanup(override.disable)
        self.private_dir = self._private_dir.name


class LessonModelTests(PrivateMediaMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.instructor = Instructor.objects.create(
            name="Alex Morgan",
            role="Senior Unreal Engine Developer",
        )
        self.course = self.create_course("Unreal Engine 5 Fundamentals")
        self.other_course = self.create_course("Lighting and Atmosphere")

    def create_course(self, title):
        return Course.objects.create(
            title=title,
            instructor=self.instructor,
            short_description=f"Short description for {title}.",
            description=f"Full description for {title}.",
            price=Decimal("49.00"),
            status=Course.Status.PUBLISHED,
        )

    def create_lesson(self, course=None, title="First Steps", **overrides):
        options = {"position": 1, "is_published": True}
        options.update(overrides)
        lesson = Lesson(course=course or self.course, title=title, **options)
        lesson.video_file.save("clip.mp4", ContentFile(SAMPLE_VIDEO), save=False)
        lesson.save()
        return lesson

    def test_str_returns_the_title(self):
        lesson = self.create_lesson(title="Blockout Basics")

        self.assertEqual(str(lesson), "Blockout Basics")

    def test_slug_is_generated_from_title(self):
        lesson = self.create_lesson(title="Blockout Your First Room")

        self.assertEqual(lesson.slug, "blockout-your-first-room")

    def test_explicit_slug_is_kept(self):
        lesson = self.create_lesson(title="Blockout Basics", slug="custom-slug")

        self.assertEqual(lesson.slug, "custom-slug")

    def test_slug_collisions_within_a_course_get_a_suffix(self):
        first = self.create_lesson(title="Intro", position=1)
        second = self.create_lesson(title="Intro", position=2)
        third = self.create_lesson(title="Intro", position=3)

        self.assertEqual(first.slug, "intro")
        self.assertEqual(second.slug, "intro-2")
        self.assertEqual(third.slug, "intro-3")

    def test_same_slug_can_be_used_in_different_courses(self):
        first = self.create_lesson(course=self.course, title="Intro")
        second = self.create_lesson(course=self.other_course, title="Intro")

        self.assertEqual(first.slug, "intro")
        self.assertEqual(second.slug, "intro")

    def test_unique_constraint_rejects_duplicate_slug_in_same_course(self):
        self.create_lesson(title="Intro", slug="intro")

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Lesson.objects.create(
                    course=self.course,
                    title="Another Intro",
                    slug="intro",
                    video_file="lessons/manual/another.mp4",
                )

    def test_lessons_are_ordered_by_position_then_creation(self):
        third = self.create_lesson(title="Third", position=3)
        first = self.create_lesson(title="First", position=1)
        second = self.create_lesson(title="Second", position=2)
        tie = self.create_lesson(title="Second Again", position=2)

        self.assertEqual(
            list(Lesson.objects.filter(course=self.course)),
            [first, second, tie, third],
        )

    def test_published_queryset_hides_drafts(self):
        published = self.create_lesson(title="Published", is_published=True)
        self.create_lesson(title="Draft", is_published=False, position=2)

        self.assertEqual(list(Lesson.objects.published()), [published])

    def test_get_absolute_url(self):
        lesson = self.create_lesson(title="First Steps")

        self.assertEqual(
            lesson.get_absolute_url(),
            "/learning/courses/unreal-engine-5-fundamentals/lessons/first-steps/",
        )

    def test_deleting_a_course_deletes_its_lessons(self):
        self.create_lesson()

        self.course.delete()

        self.assertFalse(Lesson.objects.exists())

    def test_video_is_stored_in_private_media_not_public_media(self):
        lesson = self.create_lesson()

        self.assertTrue(lesson.video_file.name.startswith(f"lessons/{self.course.pk}/"))
        self.assertTrue(
            lesson.video_file.path.startswith(os.path.abspath(self.private_dir))
        )
        self.assertTrue(os.path.exists(lesson.video_file.path))
        self.assertFalse(
            lesson.video_file.path.startswith(os.path.abspath(str(settings.MEDIA_ROOT)))
        )

    def test_private_video_has_no_public_url(self):
        lesson = self.create_lesson()

        with self.assertRaises(ValueError):
            _ = lesson.video_file.url

    def test_upload_path_uses_random_name_and_keeps_known_extension(self):
        path = lesson_video_upload_to(
            SimpleNamespace(course_id=7),
            "My Original Lesson Name.MOV",
        )

        self.assertRegex(path, r"^lessons/7/[0-9a-f]{32}\.mov$")

    def test_upload_path_replaces_unknown_extensions(self):
        path = lesson_video_upload_to(SimpleNamespace(course_id=7), "notes.txt")

        self.assertRegex(path, r"^lessons/7/[0-9a-f]{32}\.mp4$")

    def test_upload_path_handles_unsaved_course(self):
        path = lesson_video_upload_to(SimpleNamespace(course_id=None), "clip.webm")

        self.assertRegex(path, r"^lessons/unassigned/[0-9a-f]{32}\.webm$")

    def test_unknown_file_extension_is_rejected_by_validation(self):
        lesson = Lesson(
            course=self.course,
            title="Not a video",
            video_file=SimpleUploadedFile("malware.exe", b"MZ"),
        )

        with self.assertRaises(ValidationError) as caught:
            lesson.full_clean()

        self.assertIn("video_file", caught.exception.message_dict)
        self.assertIn(
            "Upload an MP4, M4V, WebM, or MOV video file.",
            caught.exception.message_dict["video_file"],
        )


class StreamTokenTests(SimpleTestCase):
    def test_token_round_trips_user_and_lesson(self):
        token = make_stream_token(SimpleNamespace(pk=7), SimpleNamespace(pk=11))

        self.assertEqual(read_stream_token(token), (7, 11))

    def test_tokens_differ_per_user_and_lesson(self):
        first = make_stream_token(SimpleNamespace(pk=7), SimpleNamespace(pk=11))
        second = make_stream_token(SimpleNamespace(pk=8), SimpleNamespace(pk=11))
        third = make_stream_token(SimpleNamespace(pk=7), SimpleNamespace(pk=12))

        self.assertNotEqual(first, second)
        self.assertNotEqual(first, third)

    def test_tampered_token_is_rejected(self):
        token = make_stream_token(SimpleNamespace(pk=7), SimpleNamespace(pk=11))
        replacement = "A" if token[-1] != "A" else "B"

        self.assertIsNone(read_stream_token(token[:-1] + replacement))

    def test_empty_or_garbage_token_is_rejected(self):
        self.assertIsNone(read_stream_token(""))
        self.assertIsNone(read_stream_token("not-a-real-token"))
        self.assertIsNone(read_stream_token("7:11:9999999999:forged"))

    @override_settings(LESSON_STREAM_TOKEN_MAX_AGE=-1)
    def test_expired_token_is_rejected(self):
        token = make_stream_token(SimpleNamespace(pk=7), SimpleNamespace(pk=11))

        self.assertIsNone(read_stream_token(token))


class ByteRangeTests(SimpleTestCase):
    def test_missing_or_unsupported_header_means_full_file(self):
        self.assertIsNone(parse_byte_range(None, 100))
        self.assertIsNone(parse_byte_range("", 100))
        self.assertIsNone(parse_byte_range("items=0-10", 100))
        self.assertIsNone(parse_byte_range("bytes=", 100))

    def test_multiple_ranges_fall_back_to_full_file(self):
        self.assertIsNone(parse_byte_range("bytes=0-1,10-20", 100))

    def test_explicit_range(self):
        self.assertEqual(parse_byte_range("bytes=0-9", 100), (0, 9))
        self.assertEqual(parse_byte_range("bytes=10-19", 100), (10, 19))
        self.assertEqual(parse_byte_range("bytes=99-99", 100), (99, 99))

    def test_open_ended_range_runs_to_end_of_file(self):
        self.assertEqual(parse_byte_range("bytes=90-", 100), (90, 99))
        self.assertEqual(parse_byte_range("bytes=0-", 100), (0, 99))

    def test_suffix_range_returns_last_bytes(self):
        self.assertEqual(parse_byte_range("bytes=-10", 100), (90, 99))

    def test_suffix_larger_than_file_starts_at_zero(self):
        self.assertEqual(parse_byte_range("bytes=-500", 100), (0, 99))

    def test_end_beyond_file_is_clamped(self):
        self.assertEqual(parse_byte_range("bytes=95-500", 100), (95, 99))

    def test_whitespace_around_range_is_tolerated(self):
        self.assertEqual(parse_byte_range("bytes= 0-9 ", 100), (0, 9))

    def test_unsatisfiable_ranges_raise(self):
        for header in (
            "bytes=100-",
            "bytes=120-130",
            "bytes=20-10",
            "bytes=-0",
            "bytes=-",
            "bytes=x-5",
            "bytes=5-x",
            "bytes=-x",
        ):
            with self.subTest(header=header):
                with self.assertRaises(RangeNotSatisfiable):
                    parse_byte_range(header, 100)

    def test_any_range_on_empty_file_is_unsatisfiable(self):
        self.assertIsNone(parse_byte_range(None, 0))

        with self.assertRaises(RangeNotSatisfiable):
            parse_byte_range("bytes=0-", 0)

    def test_video_content_types(self):
        self.assertEqual(video_content_type("lessons/1/clip.mp4"), "video/mp4")
        self.assertEqual(video_content_type("lessons/1/clip.M4V"), "video/mp4")
        self.assertEqual(video_content_type("lessons/1/clip.webm"), "video/webm")
        self.assertEqual(video_content_type("lessons/1/clip.mov"), "video/quicktime")
        self.assertEqual(
            video_content_type("lessons/1/clip.bin"),
            "application/octet-stream",
        )


class LessonViewTestCase(PrivateMediaMixin, LearningTestBase):
    """Learning test data plus private media and lesson helpers."""

    def create_lesson(self, course=None, title="Lesson", **overrides):
        course = course or self.published
        options = {
            "position": 1,
            "duration_seconds": 0,
            "is_published": True,
            "summary": "",
            "description": "",
        }
        options.update(overrides)
        content = options.pop("content", SAMPLE_VIDEO)
        filename = options.pop("filename", "lesson.mp4")
        lesson = Lesson(course=course, title=title, **options)
        if content is None:
            lesson.video_file.name = f"lessons/{course.pk}/missing.mp4"
        else:
            lesson.video_file.save(filename, ContentFile(content), save=False)
        lesson.save()
        return lesson

    def enroll(self, user, course):
        return Enrollment.objects.create(user=user, course=course)


class LessonStreamViewTests(LessonViewTestCase):
    def setUp(self):
        super().setUp()
        self.enroll(self.learner, self.published)
        self.lesson = self.create_lesson(title="Blockout Basics")

    def stream_request(
        self,
        lesson=None,
        *,
        user="learner",
        token="auto",
        method="get",
        **extra,
    ):
        lesson = lesson or self.lesson
        url = reverse(
            "learning:lesson_stream",
            kwargs={"course_slug": lesson.course.slug, "lesson_slug": lesson.slug},
        )
        if user is None:
            self.client.logout()
        else:
            account = self.learner if user == "learner" else self.other_learner
            self.client.force_login(account)
            if token == "auto":
                token = make_stream_token(account, lesson)
        if token:
            url += "?" + urlencode({"token": token})
        return getattr(self.client, method)(url, **extra)

    def test_anonymous_request_is_forbidden_without_redirect(self):
        response = self.stream_request(user=None, token="")

        self.assertEqual(response.status_code, 403)
        self.assertNotIn("Location", response)
        self.assertEqual(response["Content-Type"], "text/plain; charset=utf-8")
        self.assertContains(response, "Sign in to play this lesson.", status_code=403)

    def test_anonymous_request_with_someone_elses_token_is_forbidden(self):
        token = make_stream_token(self.learner, self.lesson)

        response = self.stream_request(user=None, token=token)

        self.assertEqual(response.status_code, 403)

    def test_enrolled_learner_streams_the_full_video(self):
        response = self.stream_request()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "video/mp4")
        self.assertEqual(response["Content-Length"], str(len(SAMPLE_VIDEO)))
        self.assertEqual(response["Accept-Ranges"], "bytes")
        self.assertEqual(b"".join(response.streaming_content), SAMPLE_VIDEO)

    def test_response_headers_discourage_caching_and_downloading(self):
        response = self.stream_request()

        self.assertEqual(response["X-Content-Type-Options"], "nosniff")
        self.assertIn("private", response["Cache-Control"])
        self.assertIn("no-store", response["Cache-Control"])
        self.assertIn("max-age=0", response["Cache-Control"])
        self.assertTrue(response["Content-Disposition"].startswith("inline;"))
        self.assertNotIn("attachment", response["Content-Disposition"])
        self.assertIn(f'filename="lesson-{self.lesson.pk}.mp4"', response["Content-Disposition"])
        self.assertEqual(b"".join(response.streaming_content), SAMPLE_VIDEO)

    def test_missing_token_is_forbidden(self):
        response = self.stream_request(token="")

        self.assertEqual(response.status_code, 403)
        self.assertContains(response, "not valid for your account", status_code=403)

    def test_garbage_token_is_forbidden(self):
        response = self.stream_request(token="forged-token")

        self.assertEqual(response.status_code, 403)

    def test_token_for_another_lesson_is_rejected(self):
        other_lesson = self.create_lesson(title="Next Lesson", position=2)
        token = make_stream_token(self.learner, self.lesson)

        response = self.stream_request(lesson=other_lesson, token=token)

        self.assertEqual(response.status_code, 403)

    def test_token_for_another_user_is_rejected(self):
        token = make_stream_token(self.other_learner, self.lesson)

        response = self.stream_request(user="learner", token=token)

        self.assertEqual(response.status_code, 403)

    def test_unenrolled_learner_is_forbidden_even_with_a_valid_token(self):
        response = self.stream_request(user="other")

        self.assertEqual(response.status_code, 403)
        self.assertContains(
            response,
            "Enroll in this course to play its lessons.",
            status_code=403,
        )

    def test_enrollment_in_another_course_does_not_unlock_the_lesson(self):
        self.enroll(self.other_learner, self.second_published)

        response = self.stream_request(user="other")

        self.assertEqual(response.status_code, 403)

    @override_settings(LESSON_STREAM_TOKEN_MAX_AGE=-1)
    def test_expired_token_is_forbidden(self):
        response = self.stream_request()

        self.assertEqual(response.status_code, 403)

    def test_draft_lesson_returns_404(self):
        draft_lesson = self.create_lesson(title="Draft Lesson", is_published=False)

        response = self.stream_request(lesson=draft_lesson)

        self.assertEqual(response.status_code, 404)

    def test_lesson_in_a_draft_course_returns_404(self):
        draft_course_lesson = self.create_lesson(course=self.draft, title="Hidden")

        response = self.stream_request(lesson=draft_course_lesson)

        self.assertEqual(response.status_code, 404)

    def test_unknown_lesson_returns_404(self):
        self.client.force_login(self.learner)

        response = self.client.get(
            reverse(
                "learning:lesson_stream",
                kwargs={
                    "course_slug": self.published.slug,
                    "lesson_slug": "not-a-real-lesson",
                },
            )
        )

        self.assertEqual(response.status_code, 404)

    def test_missing_video_file_returns_404(self):
        lesson_without_file = self.create_lesson(title="No File", content=None)

        response = self.stream_request(lesson=lesson_without_file)

        self.assertEqual(response.status_code, 404)

    def test_range_request_returns_partial_content(self):
        response = self.stream_request(HTTP_RANGE="bytes=0-9")

        self.assertEqual(response.status_code, 206)
        self.assertEqual(response["Content-Range"], f"bytes 0-9/{len(SAMPLE_VIDEO)}")
        self.assertEqual(response["Content-Length"], "10")
        self.assertEqual(response["Accept-Ranges"], "bytes")
        self.assertEqual(b"".join(response.streaming_content), SAMPLE_VIDEO[:10])

    def test_open_ended_range_streams_to_the_end(self):
        total = len(SAMPLE_VIDEO)

        response = self.stream_request(HTTP_RANGE="bytes=90-")

        self.assertEqual(response.status_code, 206)
        self.assertEqual(response["Content-Range"], f"bytes 90-{total - 1}/{total}")
        self.assertEqual(response["Content-Length"], "10")
        self.assertEqual(b"".join(response.streaming_content), SAMPLE_VIDEO[90:])

    def test_suffix_range_streams_the_last_bytes(self):
        total = len(SAMPLE_VIDEO)

        response = self.stream_request(HTTP_RANGE="bytes=-12")

        self.assertEqual(response.status_code, 206)
        self.assertEqual(
            response["Content-Range"],
            f"bytes {total - 12}-{total - 1}/{total}",
        )
        self.assertEqual(b"".join(response.streaming_content), SAMPLE_VIDEO[-12:])

    def test_range_end_beyond_file_is_clamped(self):
        total = len(SAMPLE_VIDEO)

        response = self.stream_request(HTTP_RANGE="bytes=95-5000")

        self.assertEqual(response.status_code, 206)
        self.assertEqual(response["Content-Range"], f"bytes 95-{total - 1}/{total}")
        self.assertEqual(b"".join(response.streaming_content), SAMPLE_VIDEO[95:])

    def test_range_start_beyond_file_returns_416(self):
        response = self.stream_request(HTTP_RANGE="bytes=100-")

        self.assertEqual(response.status_code, 416)
        self.assertEqual(response["Content-Range"], f"bytes */{len(SAMPLE_VIDEO)}")
        self.assertEqual(response["Accept-Ranges"], "bytes")

    def test_reversed_range_returns_416(self):
        response = self.stream_request(HTTP_RANGE="bytes=20-10")

        self.assertEqual(response.status_code, 416)

    def test_head_request_returns_headers_without_a_body(self):
        response = self.stream_request(method="head")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "video/mp4")
        self.assertEqual(response["Content-Length"], str(len(SAMPLE_VIDEO)))
        self.assertEqual(response["Accept-Ranges"], "bytes")
        self.assertEqual(response.content, b"")

    def test_post_is_not_allowed(self):
        response = self.stream_request(method="post")

        self.assertEqual(response.status_code, 405)

    @override_settings(LESSON_STREAM_CHUNK_SIZE=4)
    def test_stream_is_sent_in_configured_chunks(self):
        lesson = self.create_lesson(title="Chunky", content=b"0123456789", position=2)

        response = self.stream_request(lesson=lesson)
        chunks = list(response.streaming_content)

        self.assertEqual([len(chunk) for chunk in chunks], [4, 4, 2])
        self.assertEqual(b"".join(chunks), b"0123456789")

    def test_webm_video_is_served_with_webm_content_type(self):
        lesson = self.create_lesson(
            title="WebM Lesson",
            filename="clip.webm",
            content=b"webm-bytes",
            position=2,
        )

        response = self.stream_request(lesson=lesson)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "video/webm")
        self.assertIn('.webm"', response["Content-Disposition"])
        self.assertEqual(b"".join(response.streaming_content), b"webm-bytes")


class LessonDetailViewTests(LessonViewTestCase):
    def setUp(self):
        super().setUp()
        self.first = self.create_lesson(
            title="First Steps",
            position=1,
            duration_seconds=300,
            summary="Open the editor.",
            description="Welcome to the workshop.",
        )
        self.second = self.create_lesson(
            title="Blockout Basics",
            position=2,
            duration_seconds=725,
            summary="Shape a playable space.",
        )
        self.third = self.create_lesson(
            title="Lighting Pass",
            position=3,
            duration_seconds=0,
        )
        self.draft_lesson = self.create_lesson(
            title="Bonus Draft",
            position=4,
            is_published=False,
        )
        self.other_course_lesson = self.create_lesson(
            course=self.second_published,
            title="Lighting Theory",
        )

    def test_anonymous_visitor_is_sent_to_login_and_back(self):
        response = self.client.get(self.first.get_absolute_url())

        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.url.startswith(reverse("accounts:login")))
        self.assertIn("next=", response.url)
        self.assertIn(self.first.get_absolute_url(), unquote(response.url))

    def test_unenrolled_learner_is_sent_to_the_course_page(self):
        self.client.force_login(self.other_learner)

        response = self.client.get(self.first.get_absolute_url())

        self.assertRedirects(response, self.published.get_absolute_url())

    def test_unenrolled_learner_sees_an_explanation_and_no_stream_token(self):
        self.client.force_login(self.other_learner)

        response = self.client.get(self.first.get_absolute_url(), follow=True)

        self.assertContains(response, "Enroll in this course to play its lessons.")
        self.assertNotContains(response, "token=")
        self.assertNotContains(response, "<video")

    def test_enrollment_in_another_course_does_not_open_the_lesson(self):
        self.enroll(self.other_learner, self.second_published)
        self.client.force_login(self.other_learner)

        response = self.client.get(self.first.get_absolute_url())

        self.assertRedirects(response, self.published.get_absolute_url())

    def test_enrolled_learner_gets_the_player_page(self):
        self.enroll(self.learner, self.published)
        self.client.force_login(self.learner)

        response = self.client.get(self.first.get_absolute_url())

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "learning/lesson_detail.html")
        self.assertContains(response, "<h1>First Steps</h1>", html=True)
        self.assertContains(response, "Lesson 1 of 3")
        self.assertContains(response, "<video")
        self.assertContains(response, 'controlslist="nodownload noremoteplayback"')
        self.assertContains(response, 'oncontextmenu="return false;"')
        self.assertContains(response, 'preload="metadata"')
        self.assertContains(response, 'type="video/mp4"')
        self.assertContains(
            response,
            "/learning/courses/unreal-engine-5-fundamentals/lessons/first-steps/stream/?token=",
        )
        self.assertContains(response, "Welcome to the workshop.")
        self.assertContains(response, "Lesson notes")
        self.assertContains(response, "Course lessons")

    def test_page_title_and_breadcrumb(self):
        self.enroll(self.learner, self.published)
        self.client.force_login(self.learner)

        response = self.client.get(self.first.get_absolute_url())

        self.assertContains(
            response,
            "<title>First Steps | Unreal Engine 5 Fundamentals | Levelcraft</title>",
            html=True,
        )
        self.assertContains(response, 'href="/learning/my-courses/"')
        self.assertContains(response, f'href="{self.published.get_absolute_url()}"')

    def test_sidebar_lists_published_lessons_only(self):
        self.enroll(self.learner, self.published)
        self.client.force_login(self.learner)

        response = self.client.get(self.second.get_absolute_url())

        self.assertContains(response, "First Steps")
        self.assertContains(response, "Blockout Basics")
        self.assertContains(response, "Lighting Pass")
        self.assertContains(response, "5 min")
        self.assertContains(response, "12 min")
        self.assertNotContains(response, "Bonus Draft")
        self.assertNotContains(response, "Lighting Theory")
        self.assertContains(
            response,
            f'class="lesson-list__item is-current" href="{self.second.get_absolute_url()}" aria-current="page"',
        )
        self.assertContains(
            response,
            f'class="lesson-list__item" href="{self.first.get_absolute_url()}"',
        )

    def test_previous_and_next_links_follow_course_order(self):
        self.enroll(self.learner, self.published)
        self.client.force_login(self.learner)

        middle = self.client.get(self.second.get_absolute_url())

        self.assertContains(middle, "Previous lesson")
        self.assertContains(middle, f'href="{self.first.get_absolute_url()}"')
        self.assertContains(middle, "Next lesson")
        self.assertContains(middle, f'href="{self.third.get_absolute_url()}"')

        first = self.client.get(self.first.get_absolute_url())

        self.assertNotContains(first, "Previous lesson")
        self.assertContains(first, "Before this")
        self.assertContains(first, "Next lesson")

        last = self.client.get(self.third.get_absolute_url())

        self.assertContains(last, "Previous lesson")
        self.assertNotContains(last, "Next lesson")
        self.assertContains(last, "Last lesson")
        self.assertContains(last, "Back to course overview")

    def test_lesson_notes_are_hidden_when_empty(self):
        self.enroll(self.learner, self.published)
        self.client.force_login(self.learner)

        response = self.client.get(self.second.get_absolute_url())

        self.assertNotContains(response, "Lesson notes")

    def test_draft_lesson_returns_404_for_enrolled_learner(self):
        self.enroll(self.learner, self.published)
        self.client.force_login(self.learner)

        response = self.client.get(self.draft_lesson.get_absolute_url())

        self.assertEqual(response.status_code, 404)

    def test_lesson_in_a_draft_course_returns_404(self):
        draft_lesson = self.create_lesson(course=self.draft, title="Hidden")
        self.client.force_login(self.learner)

        response = self.client.get(draft_lesson.get_absolute_url())

        self.assertEqual(response.status_code, 404)

    def test_lesson_url_under_the_wrong_course_returns_404(self):
        self.enroll(self.learner, self.published)
        self.client.force_login(self.learner)

        response = self.client.get(
            reverse(
                "learning:lesson_detail",
                kwargs={
                    "course_slug": self.published.slug,
                    "lesson_slug": self.other_course_lesson.slug,
                },
            )
        )

        self.assertEqual(response.status_code, 404)

    def test_rendered_stream_url_plays_for_the_same_learner(self):
        self.enroll(self.learner, self.published)
        self.client.force_login(self.learner)

        page = self.client.get(self.first.get_absolute_url())
        match = re.search(r'<source src="([^"]+)"', page.content.decode())
        self.assertIsNotNone(match)

        stream = self.client.get(unescape(match.group(1)))

        self.assertEqual(stream.status_code, 200)
        self.assertEqual(b"".join(stream.streaming_content), SAMPLE_VIDEO)


class CourseCurriculumTests(LessonViewTestCase):
    def setUp(self):
        super().setUp()
        self.first = self.create_lesson(
            title="First Steps",
            position=1,
            duration_seconds=300,
            summary="Open the editor.",
        )
        self.second = self.create_lesson(
            title="Blockout Basics",
            position=2,
            duration_seconds=3620,
            summary="Shape a playable space.",
        )
        self.draft_lesson = self.create_lesson(
            title="Bonus Draft",
            position=3,
            is_published=False,
        )
        self.other_course_lesson = self.create_lesson(
            course=self.second_published,
            title="Lighting Theory",
        )

    def test_anonymous_visitor_sees_a_locked_curriculum(self):
        response = self.client.get(self.published.get_absolute_url())

        self.assertContains(response, "Course curriculum")
        self.assertContains(response, "2 lessons")
        self.assertContains(response, "First Steps")
        self.assertContains(response, "Blockout Basics")
        self.assertContains(response, "Open the editor.")
        self.assertContains(response, "5 min")
        self.assertContains(response, "1 hr")
        self.assertContains(response, "Unlocks when you enroll")
        self.assertContains(
            response,
            "Enroll to unlock all 2 lessons and watch them in your browser.",
        )
        self.assertNotContains(response, self.draft_lesson.title)
        self.assertNotContains(response, self.other_course_lesson.title)
        self.assertNotContains(response, self.first.get_absolute_url())
        self.assertNotContains(response, "Ready to play")
        self.assertNotContains(response, "token=")
        self.assertNotContains(response, "Start learning")

    def test_curriculum_lessons_follow_course_order(self):
        response = self.client.get(self.published.get_absolute_url())
        content = response.content.decode()

        self.assertLess(content.index("First Steps"), content.index("Blockout Basics"))

    def test_signed_in_unenrolled_learner_still_sees_a_locked_curriculum(self):
        self.client.force_login(self.other_learner)

        response = self.client.get(self.published.get_absolute_url())

        self.assertContains(response, "Unlocks when you enroll")
        self.assertNotContains(response, self.first.get_absolute_url())
        self.assertNotContains(response, "Ready to play")

    def test_enrolled_learner_sees_playable_lessons_and_start_button(self):
        self.enroll(self.learner, self.published)
        self.client.force_login(self.learner)

        response = self.client.get(self.published.get_absolute_url())

        self.assertContains(response, f'href="{self.first.get_absolute_url()}"')
        self.assertContains(response, f'href="{self.second.get_absolute_url()}"')
        self.assertContains(response, "Ready to play")
        self.assertContains(response, "Pick any lesson above to start watching.")
        self.assertContains(response, "Start learning")
        self.assertContains(
            response,
            f'class="button button--light button--block enroll-card__button" href="{self.first.get_absolute_url()}"',
        )
        self.assertNotContains(response, "Unlocks when you enroll")
        self.assertNotContains(
            response,
            "Enroll to unlock all 2 lessons and watch them in your browser.",
        )
        self.assertNotContains(response, self.draft_lesson.title)

    def test_single_lesson_uses_singular_copy(self):
        course = self.create_course(
            "Materials and Shaders",
            status=Course.Status.PUBLISHED,
        )
        self.create_lesson(course=course, title="Only Lesson")

        response = self.client.get(course.get_absolute_url())

        self.assertContains(response, "1 lesson")
        self.assertContains(
            response,
            "Enroll to unlock this lesson and watch it in your browser.",
        )

    def test_course_without_published_lessons_has_no_curriculum(self):
        course = self.create_course("Lighting and Atmosphere", status=Course.Status.PUBLISHED)
        self.create_lesson(course=course, title="Still Draft", is_published=False)

        anonymous = self.client.get(course.get_absolute_url())
        self.assertNotContains(anonymous, "Course curriculum")
        self.assertNotContains(anonymous, "Still Draft")

        self.enroll(self.learner, course)
        self.client.force_login(self.learner)
        enrolled = self.client.get(course.get_absolute_url())
        self.assertNotContains(enrolled, "Course curriculum")
        self.assertContains(enrolled, "Go to My Courses")
        self.assertNotContains(enrolled, "Start learning")

    def test_enrolled_learner_can_open_the_first_lesson_from_the_curriculum(self):
        self.enroll(self.learner, self.published)
        self.client.force_login(self.learner)

        response = self.client.get(self.first.get_absolute_url())

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Lesson 1 of 2")


class MyCoursesLessonCountTests(LessonViewTestCase):
    url = reverse("learning:my_courses")

    def test_card_counts_only_published_lessons(self):
        self.enroll(self.learner, self.published)
        self.create_lesson(title="One", position=1)
        self.create_lesson(title="Two", position=2)
        self.create_lesson(title="Three", position=3, is_published=False)
        self.client.force_login(self.learner)

        response = self.client.get(self.url)

        self.assertContains(response, "&middot; 2 lessons")
        self.assertNotContains(response, "3 lessons")
        self.assertNotContains(response, "0 lessons")

    def test_card_uses_singular_lesson_count(self):
        self.enroll(self.learner, self.published)
        self.create_lesson(title="Only One")
        self.client.force_login(self.learner)

        response = self.client.get(self.url)

        self.assertContains(response, "&middot; 1 lesson")

    def test_card_omits_count_when_nothing_is_published(self):
        self.enroll(self.learner, self.published)
        self.create_lesson(title="Still Draft", is_published=False)
        self.client.force_login(self.learner)

        response = self.client.get(self.url)

        self.assertContains(response, self.published.title)
        self.assertNotContains(response, "&middot;")
        self.assertNotContains(response, "0 lessons")


class LessonAdminTests(LessonViewTestCase):
    def setUp(self):
        super().setUp()
        self.admin_user = User.objects.create_superuser(
            username="siteadmin",
            email="admin@example.com",
            password=PASSWORD,
        )
        self.client.force_login(self.admin_user)
        self.lesson = self.create_lesson(
            title="Blockout Basics",
            position=1,
            duration_seconds=610,
            is_published=True,
        )

    def test_lesson_changelist_loads(self):
        response = self.client.get(reverse("admin:learning_lesson_changelist"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Blockout Basics")
        self.assertContains(response, "Unreal Engine 5 Fundamentals")
        self.assertContains(response, "10 min")

    def test_lesson_changelist_can_search_by_course(self):
        response = self.client.get(
            reverse("admin:learning_lesson_changelist"), {"q": "Unreal Engine"}
        )

        self.assertContains(response, "Blockout Basics")

    def test_lesson_add_page_loads_and_suggests_next_position(self):
        self.create_lesson(title="Second Lesson", position=2)

        response = self.client.get(
            reverse("admin:learning_lesson_add") + f"?course={self.published.pk}"
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'name="video_file"')
        self.assertEqual(response.context["adminform"].form.initial["position"], 3)

    def test_lesson_change_page_loads(self):
        response = self.client.get(
            reverse("admin:learning_lesson_change", args=[self.lesson.pk])
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Blockout Basics")
        self.assertContains(response, "Current video")
        self.assertContains(response, "lessons/")
        self.assertContains(response, "MB")

    def test_change_page_reports_a_missing_video_file(self):
        lesson = self.create_lesson(title="Missing File", position=2, content=None)

        response = self.client.get(
            reverse("admin:learning_lesson_change", args=[lesson.pk])
        )

        self.assertContains(response, "Missing on disk")

    def test_publish_action_publishes_selected_lessons(self):
        draft_lesson = self.create_lesson(
            title="Draft Lesson", position=2, is_published=False
        )

        response = self.client.post(
            reverse("admin:learning_lesson_changelist"),
            {
                "action": "publish_lessons",
                "_selected_action": [draft_lesson.pk],
            },
        )

        self.assertEqual(response.status_code, 302)
        draft_lesson.refresh_from_db()
        self.assertTrue(draft_lesson.is_published)

    def test_unpublish_action_moves_selected_lessons_to_draft(self):
        response = self.client.post(
            reverse("admin:learning_lesson_changelist"),
            {
                "action": "unpublish_lessons",
                "_selected_action": [self.lesson.pk],
            },
        )

        self.assertEqual(response.status_code, 302)
        self.lesson.refresh_from_db()
        self.assertFalse(self.lesson.is_published)

    def test_enrollment_changelist_loads(self):
        self.enroll(self.learner, self.published)

        response = self.client.get(reverse("admin:learning_enrollment_changelist"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "learner")

    def test_lesson_admin_requires_login(self):
        self.client.logout()

        response = self.client.get(reverse("admin:learning_lesson_changelist"))

        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("admin:login"), response.url)

    def test_lesson_changelist_links_course_to_course_admin(self):
        response = self.client.get(reverse("admin:learning_lesson_changelist"))
        course_url = reverse("admin:courses_course_change", args=[self.published.pk])

        self.assertContains(
            response,
            f'<a href="{course_url}">{self.published.title}</a>',
            html=True,
        )

    def test_enrollment_changelist_links_course_to_course_admin(self):
        self.enroll(self.learner, self.published)

        response = self.client.get(reverse("admin:learning_enrollment_changelist"))
        course_url = reverse("admin:courses_course_change", args=[self.published.pk])

        self.assertContains(response, f'href="{course_url}"')
        self.assertContains(response, f">{self.published.title}</a>")

    def test_enrollment_changelist_can_filter_by_learner(self):
        self.enroll(self.learner, self.published)
        self.enroll(self.other_learner, self.second_published)

        response = self.client.get(
            reverse("admin:learning_enrollment_changelist"),
            {"user__id__exact": self.learner.pk},
        )

        self.assertContains(response, self.published.title)
        self.assertNotContains(response, self.other_learner.username)

    def test_delete_lesson_from_admin(self):
        response = self.client.post(
            reverse("admin:learning_lesson_delete", args=[self.lesson.pk]),
            {"post": "yes"},
        )

        self.assertEqual(response.status_code, 302)
        self.assertFalse(Lesson.objects.filter(pk=self.lesson.pk).exists())


class DurationDisplayFilterTests(SimpleTestCase):
    def test_zero_or_empty_is_blank(self):
        self.assertEqual(duration_display(0), "")
        self.assertEqual(duration_display(-5), "")
        self.assertEqual(duration_display(None), "")
        self.assertEqual(duration_display("not a number"), "")

    def test_seconds_only(self):
        self.assertEqual(duration_display(45), "45 sec")

    def test_minutes(self):
        self.assertEqual(duration_display(60), "1 min")
        self.assertEqual(duration_display(95), "1 min")
        self.assertEqual(duration_display(725), "12 min")

    def test_hours_and_minutes(self):
        self.assertEqual(duration_display(3600), "1 hr")
        self.assertEqual(duration_display(3661), "1 hr 1 min")
        self.assertEqual(duration_display(3900), "1 hr 5 min")
