from django.conf import settings
from django.db import models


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
