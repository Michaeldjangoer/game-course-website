import uuid
from pathlib import Path

from django.conf import settings
from django.core.validators import FileExtensionValidator
from django.db import models
from django.urls import reverse
from django.utils.text import slugify

from .storage import private_media_storage

LESSON_VIDEO_EXTENSIONS = {"mp4", "m4v", "webm", "mov"}
LESSON_SLUG_MAX_LENGTH = 220


def lesson_video_upload_to(instance, filename: str) -> str:
    """Store lesson videos under a random filename with a safe extension."""
    suffix = Path(filename).suffix.lower()
    if suffix.lstrip(".") not in LESSON_VIDEO_EXTENSIONS:
        suffix = ".mp4"
    course_part = instance.course_id or "unassigned"
    return f"lessons/{course_part}/{uuid.uuid4().hex}{suffix}"


def _unique_lesson_slug(instance: "Lesson", value: str) -> str:
    """Build a slug unique within the lesson's course, appending -2, -3, ..."""
    base_slug = slugify(value)[:200] or "lesson"
    slug = base_slug
    suffix_number = 2
    siblings = Lesson.objects.filter(course_id=instance.course_id).exclude(
        pk=instance.pk
    )

    while siblings.filter(slug=slug).exists():
        suffix = f"-{suffix_number}"
        slug = f"{base_slug[: LESSON_SLUG_MAX_LENGTH - len(suffix)]}{suffix}"
        suffix_number += 1

    return slug


class Enrollment(models.Model):
    """A learner's place in a published course."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="enrollments",
    )
    course = models.ForeignKey(
        "courses.Course",
        on_delete=models.CASCADE,
        related_name="enrollments",
    )
    enrolled_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-enrolled_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "course"],
                name="learning_enrollment_unique_user_course",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.user} in {self.course}"


class LessonQuerySet(models.QuerySet):
    def published(self):
        """Return only lessons that are visible to enrolled learners."""
        return self.filter(is_published=True)


class Lesson(models.Model):
    """One video lesson inside a course, stored in private media."""

    course = models.ForeignKey(
        "courses.Course",
        on_delete=models.CASCADE,
        related_name="lessons",
    )
    title = models.CharField(max_length=200)
    slug = models.SlugField(
        max_length=LESSON_SLUG_MAX_LENGTH,
        blank=True,
        help_text="Leave blank to generate automatically from the title.",
    )
    summary = models.CharField(
        max_length=300,
        blank=True,
        help_text="Optional one-line description shown in the curriculum.",
    )
    description = models.TextField(
        blank=True,
        help_text="Optional lesson notes shown below the video.",
    )
    position = models.PositiveIntegerField(
        default=1,
        help_text="Order of the lesson inside the course. Lower numbers come first.",
    )
    video_file = models.FileField(
        upload_to=lesson_video_upload_to,
        storage=private_media_storage,
        validators=[
            FileExtensionValidator(
                allowed_extensions=sorted(LESSON_VIDEO_EXTENSIONS),
                message="Upload an MP4, M4V, WebM, or MOV video file.",
            )
        ],
        help_text="MP4 or WebM recommended. Stored privately and streamed only to enrolled learners.",
    )
    duration_seconds = models.PositiveIntegerField(
        default=0,
        help_text="Video length in seconds, used for display in the curriculum. Leave 0 if unknown.",
    )
    is_published = models.BooleanField(
        default=False,
        help_text="Published lessons appear in the curriculum and can be played by enrolled learners.",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = LessonQuerySet.as_manager()

    class Meta:
        ordering = ["position", "pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["course", "slug"],
                name="learning_lesson_unique_course_slug",
            ),
        ]

    def __str__(self) -> str:
        return self.title

    def get_absolute_url(self) -> str:
        return reverse(
            "learning:lesson_detail",
            kwargs={"course_slug": self.course.slug, "lesson_slug": self.slug},
        )

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = _unique_lesson_slug(self, self.title)
        super().save(*args, **kwargs)
