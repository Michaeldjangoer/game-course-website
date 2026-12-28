import uuid
from pathlib import Path

from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q
from django.urls import reverse
from django.utils.text import slugify

ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".webp"}
SLUG_MAX_LENGTH = 220


def _image_upload_path(directory: str, filename: str) -> str:
    """Store images under a random filename with a safe extension."""
    suffix = Path(filename).suffix.lower()
    if suffix not in ALLOWED_IMAGE_EXTENSIONS:
        suffix = ".img"
    return f"{directory}/{uuid.uuid4().hex}{suffix}"


def course_cover_upload_to(instance, filename: str) -> str:
    return _image_upload_path("courses/covers", filename)


def instructor_avatar_upload_to(instance, filename: str) -> str:
    return _image_upload_path("instructors/avatars", filename)


def _unique_slug(instance: models.Model, value: str) -> str:
    """Build a unique slug for a model, appending -2, -3, ... on collisions."""
    base_slug = slugify(value)[:200] or "course"
    slug = base_slug
    suffix_number = 2

    while (
        instance.__class__.objects.filter(slug=slug)
        .exclude(pk=instance.pk)
        .exists()
    ):
        suffix = f"-{suffix_number}"
        slug = f"{base_slug[: SLUG_MAX_LENGTH - len(suffix)]}{suffix}"
        suffix_number += 1

    return slug


class Instructor(models.Model):
    """An instructor who teaches one or more courses."""

    name = models.CharField(max_length=120, unique=True)
    role = models.CharField(
        max_length=160,
        help_text="Short public title, for example: Senior Unreal Engine Developer.",
    )
    bio = models.TextField(blank=True)
    avatar = models.ImageField(upload_to=instructor_avatar_upload_to, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class CourseQuerySet(models.QuerySet):
    def published(self):
        """Return only courses that are visible to visitors."""
        return self.filter(status=Course.Status.PUBLISHED)


class Course(models.Model):
    """A game development course offered on the platform."""

    class Level(models.TextChoices):
        BEGINNER = "beginner", "Beginner"
        INTERMEDIATE = "intermediate", "Intermediate"
        ADVANCED = "advanced", "Advanced"
        ALL_LEVELS = "all_levels", "All levels"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        PUBLISHED = "published", "Published"

    title = models.CharField(max_length=200)
    slug = models.SlugField(
        max_length=SLUG_MAX_LENGTH,
        unique=True,
        blank=True,
        help_text="Leave blank to generate automatically from the title.",
    )
    instructor = models.ForeignKey(
        Instructor,
        on_delete=models.PROTECT,
        related_name="courses",
    )
    short_description = models.CharField(
        max_length=300,
        help_text="A short summary shown on course cards.",
    )
    description = models.TextField(
        help_text="The full course description shown on the course detail page."
    )
    cover_image = models.ImageField(
        upload_to=course_cover_upload_to,
        blank=True,
        help_text="Recommended: a landscape image with a 16:9 aspect ratio.",
    )
    price = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        validators=[MinValueValidator(0)],
        help_text="Price in USD. Set it to 0 for a free course.",
    )
    level = models.CharField(
        max_length=20,
        choices=Level.choices,
        default=Level.ALL_LEVELS,
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.DRAFT,
        db_index=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = CourseQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(price__gte=0),
                name="courses_course_price_non_negative",
            ),
        ]

    def __str__(self) -> str:
        return self.title

    @property
    def is_published(self) -> bool:
        return self.status == self.Status.PUBLISHED

    def get_absolute_url(self) -> str:
        return reverse("courses:detail", kwargs={"slug": self.slug})

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = _unique_slug(self, self.title)
        super().save(*args, **kwargs)
