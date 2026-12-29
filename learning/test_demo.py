import re
import tempfile
from html import unescape
from io import StringIO
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from courses.models import Course, Instructor
from learning.demo import (
    DEMO_COURSES,
    DEMO_INSTRUCTORS,
    DEMO_LEARNER_EMAIL,
    DEMO_LEARNER_PASSWORD,
    DEMO_LEARNER_USERNAME,
    demo_course_slugs,
    remove_demo_content,
)
from scripts.generate_demo_video import (
    CLIP_DURATION_SECONDS,
    CLIP_STYLES,
    STYLES_BY_KEY,
    DemoVideoError,
    ensure_demo_videos,
)

from .models import Enrollment, Lesson
from .tests import PrivateMediaMixin

User = get_user_model()
DUMMY_CLIP_BYTES = b"\x00\x00\x00\x18ftypmp42levelcraft-demo-clip"


def write_demo_assets(directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    for style in CLIP_STYLES:
        (directory / style.filename).write_bytes(DUMMY_CLIP_BYTES)


class DemoVideoScriptTests(SimpleTestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.output_dir = Path(self._tmp.name)

    def test_clip_styles_cover_the_three_stages_with_unique_names(self):
        self.assertEqual(len(CLIP_STYLES), 3)
        self.assertEqual(
            len({style.key for style in CLIP_STYLES}),
            len(CLIP_STYLES),
        )
        self.assertEqual(
            len({style.filename for style in CLIP_STYLES}),
            len(CLIP_STYLES),
        )
        for style in CLIP_STYLES:
            self.assertEqual(style.filename, f"levelcraft-{style.key}.mp4")
            self.assertEqual(set(style.stages), {"Blockout", "Lighting", "Packaging"})
            self.assertEqual(style.stages[0], style.label)

    def test_each_clip_starts_with_a_different_stage(self):
        starting_stages = [style.stages[0] for style in CLIP_STYLES]

        self.assertEqual(len(set(starting_stages)), 3)

    def test_clip_duration_matches_the_render_settings(self):
        self.assertEqual(CLIP_DURATION_SECONDS, 8)

    def test_existing_clips_are_kept_without_rendering(self):
        write_demo_assets(self.output_dir)

        with mock.patch(
            "scripts.generate_demo_video.render_clip",
            side_effect=AssertionError("should not render"),
        ):
            paths = ensure_demo_videos(self.output_dir)

        self.assertEqual(
            [path.name for path in paths],
            [style.filename for style in CLIP_STYLES],
        )

    def test_missing_clips_are_rendered(self):
        rendered = []
        (self.output_dir / CLIP_STYLES[0].filename).write_bytes(b"already-here")

        def fake_render(style, out_path, *, force=False, quiet=False):
            out_path.write_bytes(b"rendered-" + style.key.encode())
            rendered.append(style.key)
            return True

        with mock.patch(
            "scripts.generate_demo_video.render_clip", side_effect=fake_render
        ):
            paths = ensure_demo_videos(self.output_dir)

        self.assertEqual(rendered, [CLIP_STYLES[1].key, CLIP_STYLES[2].key])
        self.assertEqual(len(paths), 3)
        self.assertEqual(paths[0].read_bytes(), b"already-here")
        self.assertEqual(paths[1].read_bytes(), b"rendered-" + CLIP_STYLES[1].key.encode())

    def test_only_selected_variants_are_ensured(self):
        with mock.patch(
            "scripts.generate_demo_video.render_clip",
            side_effect=lambda style, out_path, **_: out_path.write_bytes(b"x") or True,
        ):
            paths = ensure_demo_videos(self.output_dir, only=["lighting"])

        self.assertEqual([path.name for path in paths], ["levelcraft-lighting.mp4"])
        self.assertEqual(
            sorted(path.name for path in self.output_dir.iterdir()),
            ["levelcraft-lighting.mp4"],
        )

    def test_unknown_variant_is_rejected(self):
        with self.assertRaises(DemoVideoError) as caught:
            ensure_demo_videos(self.output_dir, only=["cinematic"])

        self.assertIn("cinematic", str(caught.exception))
        self.assertIn("blockout", str(caught.exception))

    def test_missing_ffmpeg_gives_a_helpful_error(self):
        with mock.patch(
            "scripts.generate_demo_video.resolve_ffmpeg",
            side_effect=DemoVideoError(
                "ffmpeg was not found. Install the bundled build with "
                "`python -m pip install imageio-ffmpeg`, or install ffmpeg on your PATH."
            ),
        ):
            with self.assertRaises(DemoVideoError) as caught:
                ensure_demo_videos(self.output_dir)

        self.assertIn("pip install imageio-ffmpeg", str(caught.exception))
        self.assertFalse((self.output_dir / CLIP_STYLES[0].filename).exists())

    def test_repository_ships_small_usable_demo_clips(self):
        asset_root = Path(settings.DEMO_ASSET_ROOT)

        for style in CLIP_STYLES:
            with self.subTest(clip=style.filename):
                clip = asset_root / style.filename
                self.assertTrue(clip.is_file(), f"Missing demo clip: {clip}")
                data = clip.read_bytes()
                self.assertGreater(len(data), 1024)
                self.assertLess(len(data), 1024 * 1024)
                self.assertEqual(data[4:8], b"ftyp")


class DemoDefinitionTests(SimpleTestCase):
    def test_course_slugs_and_titles_are_unique(self):
        self.assertEqual(len(DEMO_COURSES), 4)
        self.assertEqual(len({course.slug for course in DEMO_COURSES}), 4)
        self.assertEqual(len({course.title for course in DEMO_COURSES}), 4)

    def test_catalog_has_three_published_courses_and_one_draft(self):
        statuses = [course.status for course in DEMO_COURSES]

        self.assertEqual(statuses.count(Course.Status.PUBLISHED), 3)
        self.assertEqual(statuses.count(Course.Status.DRAFT), 1)

    def test_totals_match_the_seeded_lesson_count(self):
        lessons = [lesson for course in DEMO_COURSES for lesson in course.lessons]

        self.assertEqual(len(lessons), 10)
        self.assertEqual(len({lesson.title for lesson in lessons}), 10)

    def test_every_lesson_points_at_a_known_clip_and_real_stage(self):
        for course in DEMO_COURSES:
            for lesson in course.lessons:
                with self.subTest(lesson=lesson.title):
                    self.assertIn(lesson.clip, STYLES_BY_KEY)
                    self.assertTrue(lesson.summary)
                    self.assertTrue(lesson.description)

    def test_every_course_has_a_known_instructor(self):
        instructor_names = {spec["name"] for spec in DEMO_INSTRUCTORS}

        for course in DEMO_COURSES:
            self.assertIn(course.instructor, instructor_names)

    def test_every_published_course_has_at_least_two_lessons(self):
        for course in DEMO_COURSES:
            if course.status == Course.Status.PUBLISHED:
                self.assertGreaterEqual(len(course.lessons), 2, course.title)

    def test_demo_course_slugs_returns_all_slugs(self):
        self.assertEqual(
            demo_course_slugs(),
            [course.slug for course in DEMO_COURSES],
        )


class SeedDemoCommandTests(PrivateMediaMixin, TestCase):
    def setUp(self):
        super().setUp()
        self._assets = tempfile.TemporaryDirectory()
        self.addCleanup(self._assets.cleanup)
        self.asset_dir = Path(self._assets.name)
        write_demo_assets(self.asset_dir)
        self._override = override_settings(DEMO_ASSET_ROOT=self.asset_dir)
        self._override.enable()
        self.addCleanup(self._override.disable)

    def run_seed(self, *args):
        out = StringIO()
        call_command("seed_demo", *args, stdout=out)
        return out.getvalue()

    def demo_lessons(self):
        return Lesson.objects.filter(course__slug__in=demo_course_slugs())

    def test_first_run_creates_the_whole_demo_catalog(self):
        out = self.run_seed()

        self.assertIn("Demo content is ready.", out)
        self.assertIn(DEMO_LEARNER_USERNAME, out)
        self.assertIn(DEMO_LEARNER_PASSWORD, out)
        self.assertEqual(Instructor.objects.count(), len(DEMO_INSTRUCTORS))
        self.assertEqual(Course.objects.count(), len(DEMO_COURSES))
        self.assertEqual(self.demo_lessons().count(), 10)
        self.assertEqual(self.demo_lessons().filter(is_published=True).count(), 9)
        self.assertEqual(Enrollment.objects.count(), 3)

    def test_published_and_draft_courses_are_seeded_correctly(self):
        self.run_seed()

        published = Course.objects.filter(status=Course.Status.PUBLISHED)
        draft = Course.objects.get(status=Course.Status.DRAFT)

        self.assertEqual(published.count(), 3)
        self.assertEqual(draft.slug, "demo-unreal-packaging-release")
        self.assertFalse(draft.lessons.get().is_published)
        self.assertFalse(
            Enrollment.objects.filter(course=draft).exists()
        )
        for course in published:
            self.assertEqual(course.lessons.count(), 3)

    def test_demo_learner_account_matches_the_documented_credentials(self):
        self.run_seed()

        learner = User.objects.get(username=DEMO_LEARNER_USERNAME)

        self.assertEqual(learner.email, DEMO_LEARNER_EMAIL)
        self.assertEqual(learner.first_name, "Demo")
        self.assertEqual(learner.last_name, "Learner")
        self.assertTrue(learner.check_password(DEMO_LEARNER_PASSWORD))
        self.assertFalse(learner.is_staff)
        self.assertEqual(
            set(learner.enrollments.values_list("course__status", flat=True)),
            {Course.Status.PUBLISHED},
        )

    def test_lessons_get_private_video_files_and_metadata(self):
        self.run_seed()

        for lesson in self.demo_lessons():
            with self.subTest(lesson=lesson.title):
                self.assertTrue(lesson.video_file.name.startswith("lessons/"))
                self.assertTrue(lesson.video_file.name.endswith(".mp4"))
                self.assertTrue(lesson.video_file.path.startswith(self.private_dir))
                self.assertTrue(Path(lesson.video_file.path).exists())
                self.assertEqual(
                    Path(lesson.video_file.path).read_bytes(), DUMMY_CLIP_BYTES
                )
                self.assertEqual(lesson.duration_seconds, CLIP_DURATION_SECONDS)

    def test_lesson_positions_are_numbered_from_one_in_each_course(self):
        self.run_seed()

        for course in Course.objects.filter(slug__in=demo_course_slugs()):
            positions = list(course.lessons.values_list("position", flat=True))
            self.assertEqual(positions, list(range(1, len(positions) + 1)))

    def test_running_again_refreshes_without_duplicates(self):
        self.run_seed()
        lesson_names = dict(self.demo_lessons().values_list("pk", "video_file"))
        learner = User.objects.get(username=DEMO_LEARNER_USERNAME)
        learner.set_password("changed-password-99")
        learner.save()

        out = self.run_seed()

        self.assertIn("refreshed", out)
        self.assertEqual(Instructor.objects.count(), len(DEMO_INSTRUCTORS))
        self.assertEqual(Course.objects.count(), len(DEMO_COURSES))
        self.assertEqual(self.demo_lessons().count(), 10)
        self.assertEqual(Enrollment.objects.count(), 3)
        self.assertEqual(
            dict(self.demo_lessons().values_list("pk", "video_file")),
            lesson_names,
        )
        self.assertEqual(
            len(list(Path(self.private_dir).rglob("*.mp4"))),
            10,
        )
        learner.refresh_from_db()
        self.assertTrue(learner.check_password(DEMO_LEARNER_PASSWORD))

    def test_rerun_restores_a_video_file_that_went_missing(self):
        self.run_seed()
        lesson = self.demo_lessons().first()
        old_name = lesson.video_file.name
        Path(lesson.video_file.path).unlink()

        self.run_seed()

        lesson.refresh_from_db()
        self.assertNotEqual(lesson.video_file.name, old_name)
        self.assertTrue(Path(lesson.video_file.path).exists())
        self.assertEqual(len(list(Path(self.private_dir).rglob("*.mp4"))), 10)

    def test_existing_instructor_profile_is_not_overwritten(self):
        existing = Instructor.objects.create(
            name=DEMO_INSTRUCTORS[0]["name"],
            role="Custom role written by the site owner",
            bio="Custom bio.",
        )

        self.run_seed()

        existing.refresh_from_db()
        self.assertEqual(existing.role, "Custom role written by the site owner")
        self.assertEqual(existing.bio, "Custom bio.")
        self.assertEqual(Instructor.objects.count(), len(DEMO_INSTRUCTORS))

    def test_reset_replaces_demo_data_and_removes_old_video_files(self):
        self.run_seed()
        old_paths = [Path(lesson.video_file.path) for lesson in self.demo_lessons()]
        demo_course = Course.objects.get(slug="demo-unreal-blockout-foundations")
        demo_course.title = "Edited title"
        demo_course.save()
        lesson = self.demo_lessons().first()
        lesson.title = "Edited lesson"
        lesson.save()

        out = self.run_seed("--reset")

        self.assertIn("Removed 4 courses, 10 lessons, and 1 demo learner accounts.", out)
        self.assertEqual(Course.objects.count(), len(DEMO_COURSES))
        self.assertEqual(self.demo_lessons().count(), 10)
        self.assertEqual(Enrollment.objects.count(), 3)
        self.assertEqual(Instructor.objects.count(), len(DEMO_INSTRUCTORS))
        demo_course = Course.objects.get(slug="demo-unreal-blockout-foundations")
        self.assertEqual(demo_course.title, "Unreal Engine 5: Blockout Foundations")
        self.assertFalse(self.demo_lessons().filter(title="Edited lesson").exists())
        for path in old_paths:
            self.assertFalse(path.exists(), f"old video file kept: {path}")
        self.assertEqual(len(list(Path(self.private_dir).rglob("*.mp4"))), 10)

    def test_reset_keeps_hand_made_courses_learners_and_shared_instructors(self):
        self.run_seed()
        shared_instructor = Instructor.objects.get(name=DEMO_INSTRUCTORS[0]["name"])
        own_course = Course.objects.create(
            title="My Own Course",
            instructor=shared_instructor,
            short_description="A course the site owner made by hand.",
            description="Full description.",
            price="19.00",
            status=Course.Status.PUBLISHED,
        )
        own_lesson = Lesson.objects.create(
            course=own_course,
            title="My Own Lesson",
            video_file="lessons/manual/own.mp4",
            is_published=True,
        )
        real_user = User.objects.create_user(
            username="realuser", email="real@example.com", password="TowerLamp-Build-42"
        )
        Enrollment.objects.create(user=real_user, course=own_course)

        self.run_seed("--reset")

        self.assertTrue(Course.objects.filter(pk=own_course.pk).exists())
        self.assertTrue(Lesson.objects.filter(pk=own_lesson.pk).exists())
        self.assertTrue(Instructor.objects.filter(pk=shared_instructor.pk).exists())
        self.assertTrue(User.objects.filter(pk=real_user.pk).exists())
        self.assertTrue(
            Enrollment.objects.filter(user=real_user, course=own_course).exists()
        )

    def test_reset_without_existing_demo_data_is_safe(self):
        out = self.run_seed("--reset")

        self.assertIn("Removed 0 courses, 0 lessons, and 0 demo learner accounts.", out)
        self.assertEqual(self.demo_lessons().count(), 10)

    def test_seed_uses_the_configured_demo_asset_root(self):
        with mock.patch(
            "learning.demo.ensure_demo_videos", side_effect=DemoVideoError("stop")
        ) as ensure:
            with self.assertRaises(CommandError):
                call_command("seed_demo", stdout=StringIO())

        ensure.assert_called_once_with(Path(settings.DEMO_ASSET_ROOT), quiet=True)

    def test_missing_ffmpeg_is_reported_without_partial_data(self):
        with mock.patch(
            "learning.demo.ensure_demo_videos",
            side_effect=DemoVideoError("ffmpeg was not found."),
        ):
            with self.assertRaises(CommandError) as caught:
                call_command("seed_demo", stdout=StringIO())

        self.assertIn("ffmpeg was not found.", str(caught.exception))
        self.assertIn("seed_demo", str(caught.exception))
        self.assertFalse(Course.objects.filter(slug__in=demo_course_slugs()).exists())
        self.assertFalse(User.objects.filter(username=DEMO_LEARNER_USERNAME).exists())
        self.assertEqual(Instructor.objects.count(), 0)

    def test_remove_demo_content_on_an_empty_database(self):
        self.assertEqual(remove_demo_content(), (0, 0, 0))

    def test_seeded_catalog_is_visible_on_the_public_site(self):
        self.run_seed()

        catalog = self.client.get(reverse("courses:list"))
        self.assertContains(catalog, "Unreal Engine 5: Blockout Foundations")
        self.assertContains(catalog, "Unreal Engine 5: Lighting and Atmosphere")
        self.assertContains(catalog, "Blueprints for Unreal Engine: Core Systems")
        self.assertNotContains(catalog, "Unreal Engine 5: Packaging and Release")

        detail = self.client.get(
            reverse("courses:detail", args=["demo-unreal-blockout-foundations"])
        )
        self.assertContains(detail, "Course curriculum")
        self.assertContains(detail, "3 lessons")

    def test_demo_learner_can_sign_in_and_play_the_first_lesson(self):
        self.run_seed()

        login = self.client.post(
            reverse("accounts:login"),
            {"username": DEMO_LEARNER_USERNAME, "password": DEMO_LEARNER_PASSWORD},
        )
        self.assertRedirects(login, reverse("learning:my_courses"))
        library = self.client.get(reverse("learning:my_courses"))
        self.assertContains(library, "Unreal Engine 5: Blockout Foundations")
        self.assertContains(library, "3 lessons")

        lesson = self.demo_lessons().get(
            course__slug="demo-unreal-blockout-foundations",
            position=1,
        )
        page = self.client.get(lesson.get_absolute_url())
        self.assertEqual(page.status_code, 200)
        match = re.search(r'<source src="([^"]+)"', page.content.decode())
        self.assertIsNotNone(match)
        stream = self.client.get(unescape(match.group(1)))
        self.assertEqual(stream.status_code, 200)
        self.assertEqual(b"".join(stream.streaming_content), DUMMY_CLIP_BYTES)
