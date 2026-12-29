import tempfile
from decimal import Decimal
from io import BytesIO
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, transaction
from django.db.models.deletion import ProtectedError
from django.test import TestCase
from django.urls import reverse
from PIL import Image

from learning.models import Lesson

from .models import Course, Instructor
from .templatetags.course_tags import price_display


def make_image_upload(filename="cover.png"):
    buffer = BytesIO()
    Image.new("RGB", (32, 18), color=(20, 30, 40)).save(
        buffer, format="PNG" if filename.lower().endswith(".png") else "JPEG"
    )
    content_type = "image/png" if filename.lower().endswith(".png") else "image/jpeg"
    return SimpleUploadedFile(filename, buffer.getvalue(), content_type=content_type)


class InstructorModelTests(TestCase):
    def test_str_returns_name(self):
        instructor = Instructor.objects.create(
            name="Alex Morgan",
            role="Senior Unreal Engine Developer",
        )

        self.assertEqual(str(instructor), "Alex Morgan")

    def test_avatar_is_saved_under_instructors_directory(self):
        with tempfile.TemporaryDirectory() as media_root, self.settings(
            MEDIA_ROOT=media_root
        ):
            instructor = Instructor.objects.create(
                name="Jamie Rivera",
                role="Technical Artist",
                avatar=make_image_upload("Portrait Photo.PNG"),
            )

            stored_name = instructor.avatar.name

            self.assertTrue(stored_name.startswith("instructors/avatars/"))
            self.assertTrue(stored_name.endswith(".png"))
            self.assertNotIn("Portrait Photo", stored_name)
            self.assertTrue((Path(media_root) / stored_name).exists())


class CourseModelTests(TestCase):
    def setUp(self):
        self.instructor = Instructor.objects.create(
            name="Alex Morgan",
            role="Senior Unreal Engine Developer",
        )

    def create_course(self, **overrides):
        defaults = {
            "title": "Unreal Engine 5 Fundamentals",
            "instructor": self.instructor,
            "short_description": "Learn the core Unreal Engine 5 workflow.",
            "description": "A complete, practical introduction to Unreal Engine 5.",
            "price": Decimal("49.99"),
            "level": Course.Level.BEGINNER,
        }
        defaults.update(overrides)
        return Course.objects.create(**defaults)

    def test_str_returns_title(self):
        course = self.create_course()

        self.assertEqual(str(course), "Unreal Engine 5 Fundamentals")

    def test_slug_is_generated_from_title(self):
        course = self.create_course()

        self.assertEqual(course.slug, "unreal-engine-5-fundamentals")

    def test_get_absolute_url_points_to_course_detail(self):
        course = self.create_course()

        self.assertEqual(
            course.get_absolute_url(),
            f"/courses/{course.slug}/",
        )

    def test_duplicate_titles_receive_unique_slugs(self):
        first = self.create_course(title="Lighting Masterclass")
        second = self.create_course(title="Lighting Masterclass")
        third = self.create_course(title="Lighting Masterclass")

        self.assertEqual(first.slug, "lighting-masterclass")
        self.assertEqual(second.slug, "lighting-masterclass-2")
        self.assertEqual(third.slug, "lighting-masterclass-3")

    def test_existing_slug_is_preserved_when_title_changes(self):
        course = self.create_course(slug="custom-ue5-slug")

        course.title = "A New Course Title"
        course.save()
        course.refresh_from_db()

        self.assertEqual(course.slug, "custom-ue5-slug")

    def test_title_without_slug_characters_uses_fallback_slug(self):
        first = self.create_course(title="!!!")
        second = self.create_course(title="???")

        self.assertEqual(first.slug, "course")
        self.assertEqual(second.slug, "course-2")

    def test_new_course_defaults_to_draft(self):
        course = self.create_course()

        self.assertEqual(course.status, Course.Status.DRAFT)
        self.assertFalse(course.is_published)

    def test_published_queryset_returns_only_published_courses(self):
        self.create_course(title="Draft Course")
        published = self.create_course(
            title="Published Course",
            status=Course.Status.PUBLISHED,
        )

        self.assertEqual(list(Course.objects.published()), [published])
        self.assertTrue(published.is_published)

    def test_zero_price_is_valid(self):
        course = self.create_course(price=Decimal("0.00"))

        course.full_clean()

    def test_negative_price_is_rejected_by_validation(self):
        course = self.create_course()
        course.price = Decimal("-0.01")

        with self.assertRaises(ValidationError) as context:
            course.full_clean()

        self.assertIn("price", context.exception.message_dict)

    def test_negative_price_is_rejected_by_database_constraint(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                self.create_course(title="Invalid Price", price=Decimal("-1.00"))

    def test_cover_image_is_saved_under_courses_directory(self):
        with tempfile.TemporaryDirectory() as media_root, self.settings(
            MEDIA_ROOT=media_root
        ):
            course = self.create_course(
                cover_image=make_image_upload("My Course Cover.PNG")
            )

            stored_name = course.cover_image.name

            self.assertTrue(stored_name.startswith("courses/covers/"))
            self.assertTrue(stored_name.endswith(".png"))
            self.assertNotIn("My Course Cover", stored_name)
            self.assertTrue((Path(media_root) / stored_name).exists())

    def test_instructor_cannot_be_deleted_while_courses_exist(self):
        self.create_course()

        with self.assertRaises(ProtectedError):
            self.instructor.delete()

        self.assertTrue(Instructor.objects.filter(pk=self.instructor.pk).exists())


class CourseAdminTests(TestCase):
    def setUp(self):
        self.admin_user = get_user_model().objects.create_superuser(
            username="siteadmin",
            email="admin@example.com",
            password="admin-test-password-123",
        )
        self.client.force_login(self.admin_user)
        self.instructor = Instructor.objects.create(
            name="Alex Morgan",
            role="Senior Unreal Engine Developer",
        )
        self.course = Course.objects.create(
            title="Unreal Engine 5 Fundamentals",
            instructor=self.instructor,
            short_description="Learn the core Unreal Engine 5 workflow.",
            description="A complete, practical introduction to Unreal Engine 5.",
            price=Decimal("49.99"),
            level=Course.Level.BEGINNER,
        )

    def test_course_changelist_loads(self):
        response = self.client.get(reverse("admin:courses_course_changelist"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.course.title)
        self.assertContains(response, "Publish selected courses")

    def test_course_add_page_loads(self):
        response = self.client.get(reverse("admin:courses_course_add"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Course details")

    def test_course_change_page_loads(self):
        response = self.client.get(
            reverse("admin:courses_course_change", args=[self.course.pk])
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.course.title)
        self.assertContains(response, "No cover image uploaded.")

    def test_publish_action_publishes_selected_courses(self):
        response = self.client.post(
            reverse("admin:courses_course_changelist"),
            {
                "action": "publish_courses",
                "_selected_action": [self.course.pk],
            },
        )

        self.assertEqual(response.status_code, 302)
        self.course.refresh_from_db()
        self.assertEqual(self.course.status, Course.Status.PUBLISHED)

    def test_unpublish_action_moves_selected_courses_to_draft(self):
        self.course.status = Course.Status.PUBLISHED
        self.course.save()

        response = self.client.post(
            reverse("admin:courses_course_changelist"),
            {
                "action": "unpublish_courses",
                "_selected_action": [self.course.pk],
            },
        )

        self.assertEqual(response.status_code, 302)
        self.course.refresh_from_db()
        self.assertEqual(self.course.status, Course.Status.DRAFT)

    def test_instructor_changelist_loads(self):
        response = self.client.get(reverse("admin:courses_instructor_changelist"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.instructor.name)

    def add_lesson(self, title, is_published=True, position=1):
        return Lesson.objects.create(
            course=self.course,
            title=title,
            position=position,
            is_published=is_published,
            video_file="lessons/qa/clip.mp4",
        )

    def test_admin_is_branded_for_levelcraft(self):
        index = self.client.get(reverse("admin:index"))
        changelist = self.client.get(reverse("admin:courses_course_changelist"))

        self.assertContains(index, "Levelcraft administration")
        self.assertContains(index, "Courses, lessons, and learners")
        self.assertContains(index, 'href="/static/img/favicon.svg"')
        self.assertContains(changelist, "Levelcraft administration")
        self.assertContains(changelist, "<title>Select course to change | Levelcraft admin</title>", html=True)

    def test_course_changelist_offers_to_add_a_first_lesson(self):
        response = self.client.get(reverse("admin:courses_course_changelist"))
        add_url = reverse("admin:learning_lesson_add") + f"?course={self.course.pk}"

        self.assertContains(response, "Add first lesson")
        self.assertContains(response, f'href="{add_url}"')

    def test_course_changelist_shows_published_lesson_counts(self):
        self.add_lesson("First Steps", True, 1)
        self.add_lesson("Bonus Draft", False, 2)

        response = self.client.get(reverse("admin:courses_course_changelist"))
        list_url = (
            reverse("admin:learning_lesson_changelist")
            + f"?course__id__exact={self.course.pk}"
        )

        self.assertContains(response, "1 of 2 published")
        self.assertContains(response, f'href="{list_url}"')

    def test_course_change_page_shows_lessons_overview_and_links(self):
        self.add_lesson("First Steps", True, 1)
        self.add_lesson("Bonus Draft", False, 2)

        response = self.client.get(
            reverse("admin:courses_course_change", args=[self.course.pk])
        )
        list_url = (
            reverse("admin:learning_lesson_changelist")
            + f"?course__id__exact={self.course.pk}"
        )
        add_url = reverse("admin:learning_lesson_add") + f"?course={self.course.pk}"

        self.assertContains(response, "2 lessons, 1 published.")
        self.assertContains(response, f'href="{list_url}"')
        self.assertContains(response, f'href="{add_url}"')

    def test_course_change_page_reports_no_lessons_yet(self):
        response = self.client.get(
            reverse("admin:courses_course_change", args=[self.course.pk])
        )

        self.assertContains(response, "No lessons yet.")
        self.assertContains(response, "Manage lessons")

    def test_course_add_page_explains_saving_before_adding_lessons(self):
        response = self.client.get(reverse("admin:courses_course_add"))

        self.assertContains(response, "Save the course first")
        self.assertNotContains(response, "Manage lessons")

    def test_lessons_link_filters_the_lesson_changelist_to_the_course(self):
        self.add_lesson("First Steps", True, 1)
        other_course = Course.objects.create(
            title="Lighting and Atmosphere",
            instructor=self.instructor,
            short_description="Light a scene.",
            description="Full description.",
            price=Decimal("19.00"),
        )
        Lesson.objects.create(
            course=other_course,
            title="Other Course Lesson",
            video_file="lessons/qa/other.mp4",
        )

        response = self.client.get(
            reverse("admin:learning_lesson_changelist"),
            {"course__id__exact": self.course.pk},
        )

        self.assertContains(response, "First Steps")
        self.assertNotContains(response, "Other Course Lesson")

    def test_instructor_changelist_links_to_their_courses(self):
        response = self.client.get(reverse("admin:courses_instructor_changelist"))
        filter_url = (
            reverse("admin:courses_course_changelist")
            + f"?instructor__id__exact={self.instructor.pk}"
        )

        self.assertContains(response, f'href="{filter_url}"')
        self.assertContains(response, "1 course</a>")

    def test_instructor_changelist_uses_plural_for_several_courses(self):
        Course.objects.create(
            title="Lighting and Atmosphere",
            instructor=self.instructor,
            short_description="Light a scene.",
            description="Full description.",
            price=Decimal("19.00"),
        )

        response = self.client.get(reverse("admin:courses_instructor_changelist"))

        self.assertContains(response, "2 courses</a>")

    def test_course_changelist_requires_login(self):
        self.client.logout()

        response = self.client.get(reverse("admin:courses_course_changelist"))

        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("admin:login"), response.url)


class PriceDisplayFilterTests(TestCase):
    def test_zero_price_is_free(self):
        self.assertEqual(price_display(Decimal("0.00")), "Free")

    def test_whole_dollar_price_omits_cents(self):
        self.assertEqual(price_display(Decimal("49.00")), "$49")

    def test_price_with_cents_keeps_two_decimals(self):
        self.assertEqual(price_display(Decimal("49.50")), "$49.50")

    def test_large_price_includes_thousands_separator(self):
        self.assertEqual(price_display(Decimal("1299.99")), "$1,299.99")


class CourseCatalogViewTests(TestCase):
    def setUp(self):
        self.instructor = Instructor.objects.create(
            name="Alex Morgan",
            role="Senior Unreal Engine Developer",
            bio="Alex has spent a decade building environments and gameplay systems.",
        )
        self.published = Course.objects.create(
            title="Unreal Engine 5 Fundamentals",
            instructor=self.instructor,
            short_description="Learn the core Unreal Engine 5 workflow.",
            description="First paragraph of the course description.\n\nSecond paragraph.",
            price=Decimal("49.99"),
            level=Course.Level.BEGINNER,
            status=Course.Status.PUBLISHED,
        )
        self.draft = Course.objects.create(
            title="Draft Lighting Course",
            instructor=self.instructor,
            short_description="A course that is still being prepared.",
            description="Not ready for visitors yet.",
            price=Decimal("79.00"),
            level=Course.Level.INTERMEDIATE,
        )

    def test_course_list_shows_only_published_courses(self):
        response = self.client.get(reverse("courses:list"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "courses/course_list.html")
        self.assertContains(response, self.published.title)
        self.assertContains(response, self.published.get_absolute_url())
        self.assertNotContains(response, self.draft.title)
        self.assertContains(response, "1 course available")

    def test_course_list_shows_empty_state_when_no_courses_are_published(self):
        self.published.delete()

        response = self.client.get(reverse("courses:list"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "New courses are on their way")
        self.assertNotContains(response, self.draft.title)

    def test_published_course_detail_renders(self):
        response = self.client.get(self.published.get_absolute_url())

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "courses/course_detail.html")
        self.assertContains(response, self.published.title)
        self.assertContains(response, self.published.short_description)
        self.assertContains(response, "First paragraph of the course description.")
        self.assertContains(response, self.instructor.name)
        self.assertContains(response, self.instructor.role)
        self.assertContains(response, "$49.99")
        self.assertContains(response, "Sign in to enroll")
        self.assertContains(response, "Create an account")
        self.assertContains(response, "course-cover--fallback")
        self.assertNotContains(response, "More courses")
        self.assertNotContains(response, f'action="{reverse("learning:enroll", args=[self.published.slug])}"')

    def test_draft_course_detail_returns_404(self):
        response = self.client.get(self.draft.get_absolute_url())

        self.assertEqual(response.status_code, 404)
        self.assertTemplateUsed(response, "404.html")
        self.assertNotContains(response, self.draft.title, status_code=404)

    def test_unknown_course_detail_returns_404(self):
        response = self.client.get(reverse("courses:detail", args=["not-a-course"]))

        self.assertEqual(response.status_code, 404)

    def test_breadcrumb_links_back_to_course_list(self):
        response = self.client.get(self.published.get_absolute_url())

        self.assertContains(response, 'aria-label="Breadcrumb"')
        self.assertContains(response, f'href="{reverse("courses:list")}"')

    def test_catalog_marks_courses_nav_as_current(self):
        response = self.client.get(reverse("courses:list"))

        self.assertContains(response, 'class="is-active" aria-current="true">Courses</a>')

    def test_detail_shows_related_published_courses(self):
        related = Course.objects.create(
            title="Lighting and Atmosphere in Unreal Engine",
            instructor=self.instructor,
            short_description="Build cinematic lighting for your game worlds.",
            description="Related course description.",
            price=Decimal("69.00"),
            level=Course.Level.INTERMEDIATE,
            status=Course.Status.PUBLISHED,
        )

        response = self.client.get(self.published.get_absolute_url())

        self.assertContains(response, "More courses")
        self.assertContains(response, related.title)
        self.assertContains(response, related.get_absolute_url())
        self.assertNotContains(response, self.draft.title)

    def test_free_course_shows_free_price(self):
        self.published.price = Decimal("0.00")
        self.published.save()

        response = self.client.get(self.published.get_absolute_url())

        self.assertContains(response, "Free")
