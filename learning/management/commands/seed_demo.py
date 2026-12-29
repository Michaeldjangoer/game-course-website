from django.core.management.base import BaseCommand, CommandError

from learning.demo import (
    DEMO_LEARNER_PASSWORD,
    DEMO_LEARNER_USERNAME,
    seed_demo_content,
)
from scripts.generate_demo_video import DemoVideoError


class Command(BaseCommand):
    help = (
        "Create the demo instructors, courses, lessons with original video clips, "
        "and the demo learner account. Safe to run more than once."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--reset",
            action="store_true",
            help=(
                "Remove the demo courses, their lessons and videos, and the demo "
                "learner first, then create everything fresh."
            ),
        )

    def handle(self, *args, **options):
        try:
            summary = seed_demo_content(reset=options["reset"])
        except DemoVideoError as exc:
            raise CommandError(
                f"{exc} Then run `python manage.py seed_demo` again."
            ) from exc

        if options["reset"]:
            self.stdout.write(
                f"Removed {summary.removed_courses} courses, "
                f"{summary.removed_lessons} lessons, and "
                f"{summary.removed_learners} demo learner accounts."
            )

        self.stdout.write(
            self.style.SUCCESS("Demo content is ready.")
        )
        self.stdout.write(
            f"  Instructors added: {summary.instructors_created}\n"
            f"  Courses created: {summary.courses_created}, refreshed: {summary.courses_updated}\n"
            f"  Lessons created: {summary.lessons_created}, refreshed: {summary.lessons_updated}\n"
            f"  Lesson videos restored: {summary.videos_restored}\n"
            f"  Enrollments added: {summary.enrollments_created}\n"
            f"  Demo learner account created: {'yes' if summary.learner_created else 'no (refreshed)'}"
        )
        self.stdout.write(
            f"Sign in as {DEMO_LEARNER_USERNAME} / {DEMO_LEARNER_PASSWORD} "
            "to open the demo courses and play their lessons."
        )
