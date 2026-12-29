"""Demo catalog and seeding helpers for local exploration.

``python manage.py seed_demo`` uses this module to create two instructors, four
courses (three published and one draft), ten lessons with original generated
video clips from ``demo_assets/``, and a demo learner enrolled in the published
courses. Seeding is idempotent so it can be run again at any time.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile

from courses.models import Course, Instructor
from scripts.generate_demo_video import (
    CLIP_DURATION_SECONDS,
    CLIP_STYLES,
    ensure_demo_videos,
)

from .models import Enrollment, Lesson

DEMO_LEARNER_USERNAME = "demo_learner"
DEMO_LEARNER_EMAIL = "demo.learner@example.com"
DEMO_LEARNER_PASSWORD = "Levelcraft-Demo-01"
DEMO_LEARNER_FIRST_NAME = "Demo"
DEMO_LEARNER_LAST_NAME = "Learner"


@dataclass(frozen=True)
class DemoLesson:
    title: str
    summary: str
    description: str
    clip: str


@dataclass(frozen=True)
class DemoCourse:
    slug: str
    title: str
    instructor: str
    level: str
    price: Decimal
    status: str
    short_description: str
    description: str
    lessons: tuple[DemoLesson, ...]


DEMO_INSTRUCTORS: tuple[dict[str, str], ...] = (
    {
        "name": "Maya Chen",
        "role": "Technical Artist and Unreal Engine Mentor",
        "bio": (
            "Maya works on stylised environments, lighting, and look development in "
            "Unreal Engine. She likes breaking large scenes down into small, buildable "
            "steps that fit into an evening of practice."
        ),
    },
    {
        "name": "Daniel Okafor",
        "role": "Gameplay Programmer and Unreal Engine Instructor",
        "bio": (
            "Daniel builds gameplay systems and prototypes in Unreal Engine, with a "
            "focus on Blueprint tools that stay readable as a project grows."
        ),
    },
)

DEMO_COURSES: tuple[DemoCourse, ...] = (
    DemoCourse(
        slug="demo-unreal-blockout-foundations",
        title="Unreal Engine 5: Blockout Foundations",
        instructor="Maya Chen",
        level=Course.Level.BEGINNER,
        price=Decimal("0.00"),
        status=Course.Status.PUBLISHED,
        short_description=(
            "Build a playable greybox level from an empty viewport using simple "
            "blockout tools and a clear checklist."
        ),
        description=(
            "A hands-on first course for anyone who has opened Unreal Engine and "
            "wondered where to start.\n\n"
            "You will create a fresh project, block out a small room with basic "
            "shapes, and walk through your level to test the flow. Every lesson "
            "ends with a short checklist so you always know what to try next."
        ),
        lessons=(
            DemoLesson(
                title="Set up your project and first level",
                summary=(
                    "Create a project, open a level, and learn the viewport controls "
                    "you will use in every session."
                ),
                description=(
                    "In this lesson you will create a fresh Unreal Engine 5 project "
                    "and open your first level.\n\n"
                    "What to do:\n"
                    "- Choose the Games template and pick a blank or basic level.\n"
                    "- Save the level in your project folder before you change anything.\n"
                    "- Practise moving the camera with the right mouse button, WASD, "
                    "and the scroll wheel.\n\n"
                    "When you finish, you should be able to move around your level "
                    "comfortably without touching the menus."
                ),
                clip="blockout",
            ),
            DemoLesson(
                title="Block out your first room",
                summary=(
                    "Use simple shapes to set the size and flow of a room before you "
                    "add any detail."
                ),
                description=(
                    "Blockout is where you decide how a space feels to move through. "
                    "Simple shapes keep the focus on scale and layout.\n\n"
                    "What to do:\n"
                    "- Add a floor, four walls, and a ceiling from the Shapes tool.\n"
                    "- Switch to a top-down view to check the proportions of the room.\n"
                    "- Leave the doorway wide enough to walk through without slowing down.\n"
                    "- Keep the materials grey so detail does not distract you yet.\n\n"
                    "Save the level and walk around it from a first-person view. If "
                    "the room reads clearly as a grey box, the blockout is doing its job."
                ),
                clip="blockout",
            ),
            DemoLesson(
                title="Add a goal and test your loop",
                summary=(
                    "Place a start point, a goal marker, and a light, then play through "
                    "the space to check it works."
                ),
                description=(
                    "A blockout becomes a level when a player has somewhere to go.\n\n"
                    "What to do:\n"
                    "- Drop a Player Start near the doorway so you begin outside the room.\n"
                    "- Place a simple goal marker on the far side of the room.\n"
                    "- Add one light so the goal is visible from the entrance.\n"
                    "- Press Play and walk the route. Note anything that feels cramped "
                    "or confusing.\n\n"
                    "Adjust the room until the path from start to goal is easy to read."
                ),
                clip="packaging",
            ),
        ),
    ),
    DemoCourse(
        slug="demo-unreal-lighting-atmosphere",
        title="Unreal Engine 5: Lighting and Atmosphere",
        instructor="Maya Chen",
        level=Course.Level.INTERMEDIATE,
        price=Decimal("39.00"),
        status=Course.Status.PUBLISHED,
        short_description=(
            "Turn a greybox scene into a moody, readable space with a simple light "
            "rig, fog, and post process."
        ),
        description=(
            "Lighting is the quickest way to change how a level feels. This course "
            "takes a plain blockout and adds a small, flexible light rig that you can "
            "reuse in your own projects.\n\n"
            "You will set up key, fill, and rim lights, shape depth with fog, and use "
            "post process settings to finish the scene without crushing the details."
        ),
        lessons=(
            DemoLesson(
                title="Build a three-light rig",
                summary=(
                    "Set up a key light, a soft fill, and a rim light to give a scene "
                    "shape and depth."
                ),
                description=(
                    "A three-light rig is a reliable starting point for almost any scene.\n\n"
                    "What to do:\n"
                    "- Add a Directional Light as your key light and angle it across the room.\n"
                    "- Add a Sky Light for soft fill so shadowed areas keep some detail.\n"
                    "- Place a small point light behind the main subject as a rim light.\n"
                    "- Adjust intensity one light at a time and compare the result.\n\n"
                    "Save the lighting setup as a separate level so you can compare it "
                    "with your unlit blockout."
                ),
                clip="lighting",
            ),
            DemoLesson(
                title="Shape mood with fog and height",
                summary=(
                    "Use height fog and a subtle volumetric setting to add depth to "
                    "your scene."
                ),
                description=(
                    "Fog separates foreground, middle ground, and background.\n\n"
                    "What to do:\n"
                    "- Add an Exponential Height Fog actor to the level.\n"
                    "- Lower the fog density until distant shapes are softened, not hidden.\n"
                    "- Turn on volumetric fog and watch how the rim light cuts through it.\n"
                    "- Compare the scene with the fog on and off before you settle on a value.\n\n"
                    "Good fog should make the room feel deeper without making it harder "
                    "to read."
                ),
                clip="lighting",
            ),
            DemoLesson(
                title="Finish with post process",
                summary=(
                    "Balance exposure, bloom, and color grading so the scene feels "
                    "finished and stays readable."
                ),
                description=(
                    "Post process is the final polish pass. Small changes go a long way.\n\n"
                    "What to do:\n"
                    "- Add a Post Process Volume and enable Infinite Extent (Unbound).\n"
                    "- Set exposure manually so the camera does not fight your lighting.\n"
                    "- Reduce bloom until the brightest areas glow without washing out.\n"
                    "- Apply a gentle color grade and stop before skin or signage colors shift.\n\n"
                    "Step back from the screen and check the scene at normal brightness."
                ),
                clip="packaging",
            ),
        ),
    ),
    DemoCourse(
        slug="demo-blueprint-core-systems",
        title="Blueprints for Unreal Engine: Core Systems",
        instructor="Daniel Okafor",
        level=Course.Level.INTERMEDIATE,
        price=Decimal("49.00"),
        status=Course.Status.PUBLISHED,
        short_description=(
            "Create reusable Blueprint actors for doors, pickups, and simple game "
            "state that keep your project tidy."
        ),
        description=(
            "Blueprints are at their best when each actor does one job clearly. This "
            "course walks through three building blocks you will reuse in almost every "
            "game project.\n\n"
            "You will tidy up a messy Blueprint graph, build a door that opens on "
            "overlap, and track collectibles with a small game state object."
        ),
        lessons=(
            DemoLesson(
                title="Organise your Blueprint actors",
                summary=(
                    "Separate actors and components, add comments, and give your graphs "
                    "names you can read later."
                ),
                description=(
                    "Clean graphs are faster to change and easier to debug.\n\n"
                    "What to do:\n"
                    "- Keep one main behaviour per Blueprint actor.\n"
                    "- Move reusable parts into components where it makes sense.\n"
                    "- Add comments to each group of nodes and rename key variables.\n"
                    "- Use folders in the Content Browser so related assets sit together.\n\n"
                    "Open an older test project and tidy one Blueprint using these rules."
                ),
                clip="blockout",
            ),
            DemoLesson(
                title="Build an interactable door",
                summary=(
                    "Use a trigger volume and a timeline to swing a door open when the "
                    "player walks up."
                ),
                description=(
                    "A door is a small project that covers triggers, timelines, and rotation.\n\n"
                    "What to do:\n"
                    "- Create a Blueprint actor with a door mesh and a box trigger.\n"
                    "- On actor begin overlap, check that the overlapping actor is the player.\n"
                    "- Feed a timeline from 0 to 1 into a Lerp (Rotator) for the door mesh.\n"
                    "- Reverse the timeline on actor end overlap so the door closes behind you.\n\n"
                    "Play in the viewport and confirm the door opens smoothly from both sides."
                ),
                clip="lighting",
            ),
            DemoLesson(
                title="Track pickups with a simple game state",
                summary=(
                    "Store a counter in a central object and update it when pickup "
                    "items are collected."
                ),
                description=(
                    "Scattered counters get messy quickly. A single owner for shared "
                    "state keeps pickups simple.\n\n"
                    "What to do:\n"
                    "- Add a Game Instance class or a Game Mode that holds a collected count.\n"
                    "- Give each pickup actor an overlap event that reports itself to that owner.\n"
                    "- Update a simple on-screen counter after each pickup.\n"
                    "- Hide or destroy the pickup so it cannot be counted twice.\n\n"
                    "Test the loop by collecting every pickup in the level and checking "
                    "the final count."
                ),
                clip="packaging",
            ),
        ),
    ),
    DemoCourse(
        slug="demo-unreal-packaging-release",
        title="Unreal Engine 5: Packaging and Release",
        instructor="Daniel Okafor",
        level=Course.Level.ADVANCED,
        price=Decimal("29.00"),
        status=Course.Status.DRAFT,
        short_description=(
            "Package a project for Windows and prepare a build you can hand to "
            "players and clients."
        ),
        description=(
            "This draft course covers the last mile of a project: packaging settings, "
            "build folders, and a short pre-release checklist.\n\n"
            "It stays hidden from the public catalog until it is published."
        ),
        lessons=(
            DemoLesson(
                title="Package a Windows build",
                summary=(
                    "Review packaging settings and produce a standalone build for Windows."
                ),
                description=(
                    "A packaged build lets someone play your project without opening "
                    "the editor.\n\n"
                    "What to do:\n"
                    "- Check that your maps and game mode are listed in Project Settings.\n"
                    "- Choose Windows as the target platform and set the build configuration.\n"
                    "- Run Package Project and wait for the output folder to finish writing.\n"
                    "- Launch the packaged executable and play through the first level.\n\n"
                    "This lesson is a draft until the course is ready to publish."
                ),
                clip="packaging",
            ),
        ),
    ),
)


@dataclass
class SeedSummary:
    instructors_created: int = 0
    courses_created: int = 0
    courses_updated: int = 0
    lessons_created: int = 0
    lessons_updated: int = 0
    videos_restored: int = 0
    enrollments_created: int = 0
    learner_created: bool = False
    removed_courses: int = 0
    removed_lessons: int = 0
    removed_learners: int = 0


def demo_course_slugs() -> list[str]:
    return [course.slug for course in DEMO_COURSES]


def remove_demo_content() -> tuple[int, int, int]:
    """Delete demo courses, their lessons and videos, and the demo learner.

    Instructors are removed only when they have no other courses left, so
    hand-made catalog entries that share a name are never deleted.
    Returns ``(courses, lessons, learners)`` removed.
    """
    removed_courses = 0
    removed_lessons = 0
    for slug in demo_course_slugs():
        course = Course.objects.filter(slug=slug).first()
        if course is None:
            continue
        for lesson in course.lessons.all():
            _delete_lesson_video(lesson)
            removed_lessons += 1
        course.delete()
        removed_courses += 1

    for spec in DEMO_INSTRUCTORS:
        instructor = Instructor.objects.filter(name=spec["name"]).first()
        if instructor is not None and not instructor.courses.exists():
            instructor.delete()

    removed_learners = 0
    user_model = get_user_model()
    deleted, _ = user_model.objects.filter(username=DEMO_LEARNER_USERNAME).delete()
    if deleted:
        removed_learners = 1
    return removed_courses, removed_lessons, removed_learners


def _delete_lesson_video(lesson: Lesson) -> None:
    if not lesson.video_file or not lesson.video_file.name:
        return
    storage = lesson.video_file.storage
    try:
        if storage.exists(lesson.video_file.name):
            storage.delete(lesson.video_file.name)
    except OSError:  # pragma: no cover - best effort cleanup
        pass


def _lesson_has_video(lesson: Lesson) -> bool:
    if not lesson.video_file or not lesson.video_file.name:
        return False
    try:
        return lesson.video_file.storage.exists(lesson.video_file.name)
    except OSError:  # pragma: no cover - defensive
        return False


def _attach_video(lesson: Lesson, clip_path: Path) -> None:
    lesson.video_file.save(
        clip_path.name,
        ContentFile(clip_path.read_bytes()),
        save=True,
    )


def seed_demo_content(*, reset: bool = False, asset_dir: Path | str | None = None) -> SeedSummary:
    """Create or refresh the demo catalog. Raises ``DemoVideoError`` if clips cannot be made."""
    summary = SeedSummary()
    asset_root = Path(asset_dir) if asset_dir is not None else Path(settings.DEMO_ASSET_ROOT)

    if reset:
        (
            summary.removed_courses,
            summary.removed_lessons,
            summary.removed_learners,
        ) = remove_demo_content()

    paths = ensure_demo_videos(asset_root, quiet=True)
    clip_paths = {style.key: path for style, path in zip(CLIP_STYLES, paths)}

    instructors: dict[str, Instructor] = {}
    for spec in DEMO_INSTRUCTORS:
        instructor, created = Instructor.objects.get_or_create(
            name=spec["name"],
            defaults={"role": spec["role"], "bio": spec["bio"]},
        )
        instructors[spec["name"]] = instructor
        if created:
            summary.instructors_created += 1

    user_model = get_user_model()
    learner = user_model.objects.filter(username=DEMO_LEARNER_USERNAME).first()
    if learner is None:
        learner = user_model(username=DEMO_LEARNER_USERNAME)
        summary.learner_created = True
    learner.email = DEMO_LEARNER_EMAIL
    learner.first_name = DEMO_LEARNER_FIRST_NAME
    learner.last_name = DEMO_LEARNER_LAST_NAME
    learner.set_password(DEMO_LEARNER_PASSWORD)
    learner.save()

    for course_spec in DEMO_COURSES:
        course, course_created = Course.objects.update_or_create(
            slug=course_spec.slug,
            defaults={
                "title": course_spec.title,
                "instructor": instructors[course_spec.instructor],
                "short_description": course_spec.short_description,
                "description": course_spec.description,
                "price": course_spec.price,
                "level": course_spec.level,
                "status": course_spec.status,
            },
        )
        if course_created:
            summary.courses_created += 1
        else:
            summary.courses_updated += 1

        lesson_is_published = course.status == Course.Status.PUBLISHED
        for position, lesson_spec in enumerate(course_spec.lessons, start=1):
            lesson, lesson_created = Lesson.objects.update_or_create(
                course=course,
                title=lesson_spec.title,
                defaults={
                    "summary": lesson_spec.summary,
                    "description": lesson_spec.description,
                    "position": position,
                    "duration_seconds": CLIP_DURATION_SECONDS,
                    "is_published": lesson_is_published,
                },
            )
            if lesson_created:
                summary.lessons_created += 1
            else:
                summary.lessons_updated += 1

            if lesson_created or not _lesson_has_video(lesson):
                _attach_video(lesson, clip_paths[lesson_spec.clip])
                if not lesson_created:
                    summary.videos_restored += 1

        if course.status == Course.Status.PUBLISHED:
            _, enrollment_created = Enrollment.objects.get_or_create(
                user=learner,
                course=course,
            )
            if enrollment_created:
                summary.enrollments_created += 1

    return summary
