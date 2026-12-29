from django.contrib import admin, messages
from django.db.models import FileField, Max
from django.urls import reverse
from django.utils import timezone
from django.utils.html import format_html

from .models import Enrollment, Lesson
from .templatetags.learning_tags import duration_display
from .widgets import PrivateVideoInput


def _linked_course(course):
    url = reverse("admin:courses_course_change", args=[course.pk])
    return format_html('<a href="{}">{}</a>', url, course)


@admin.register(Enrollment)
class EnrollmentAdmin(admin.ModelAdmin):
    list_display = ("user", "course_admin_link", "enrolled_at")
    list_display_links = ("user",)
    list_filter = ("course", "enrolled_at")
    search_fields = (
        "user__username",
        "user__email",
        "course__title",
    )
    autocomplete_fields = ("user", "course")
    readonly_fields = ("enrolled_at",)
    date_hierarchy = "enrolled_at"
    list_select_related = ("user", "course")

    def get_queryset(self, request):
        return super().get_queryset(request).select_related("user", "course")

    @admin.display(description="Course", ordering="course__title")
    def course_admin_link(self, obj):
        return _linked_course(obj.course)


@admin.register(Lesson)
class LessonAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "course_admin_link",
        "position",
        "length",
        "is_published",
        "updated_at",
    )
    list_display_links = ("title",)
    list_editable = ("position", "is_published")
    list_filter = ("is_published", "course")
    search_fields = ("title", "summary", "description", "course__title")
    autocomplete_fields = ("course",)
    prepopulated_fields = {"slug": ("title",)}
    readonly_fields = ("video_status", "created_at", "updated_at")
    fieldsets = (
        (
            "Lesson details",
            {
                "fields": ("course", "title", "slug", "summary", "description"),
            },
        ),
        (
            "Placement",
            {
                "fields": ("position", "duration_seconds"),
            },
        ),
        (
            "Video",
            {
                "fields": ("video_file", "video_status"),
                "description": (
                    "Videos are saved outside the public media folder and are only "
                    "streamed to signed-in learners who are enrolled in this course."
                ),
            },
        ),
        (
            "Publishing",
            {
                "fields": ("is_published",),
            },
        ),
        (
            "Timestamps",
            {
                "fields": ("created_at", "updated_at"),
            },
        ),
    )
    actions = ("publish_lessons", "unpublish_lessons")
    list_select_related = ("course",)
    formfield_overrides = {
        FileField: {"widget": PrivateVideoInput},
    }

    def get_queryset(self, request):
        return super().get_queryset(request).select_related("course")

    @admin.display(description="Course", ordering="course__title")
    def course_admin_link(self, obj):
        return _linked_course(obj.course)

    def get_changeform_initial_data(self, request):
        """Suggest the next position when a lesson is added from a course."""
        initial = super().get_changeform_initial_data(request)
        course_id = request.GET.get("course")
        if course_id and "position" not in initial:
            try:
                last_position = Lesson.objects.filter(course_id=int(course_id)).aggregate(
                    last=Max("position")
                )["last"]
            except (TypeError, ValueError):
                last_position = None
            initial["position"] = (last_position or 0) + 1
        return initial

    @admin.display(description="Length", ordering="duration_seconds")
    def length(self, obj):
        return duration_display(obj.duration_seconds) or "Not set"

    @admin.display(description="Current video")
    def video_status(self, obj):
        if not obj or not obj.video_file:
            return "No video uploaded yet."
        try:
            size_mb = obj.video_file.size / (1024 * 1024)
        except FileNotFoundError:
            return format_html(
                "<strong>Missing on disk:</strong> {}",
                obj.video_file.name,
            )
        return format_html(
            "{} ({})",
            obj.video_file.name,
            f"{size_mb:.1f} MB",
        )

    @admin.action(description="Publish selected lessons", permissions=["change"])
    def publish_lessons(self, request, queryset):
        count = queryset.update(is_published=True, updated_at=timezone.now())
        label = "lesson" if count == 1 else "lessons"
        self.message_user(request, f"{count} {label} published.", messages.SUCCESS)

    @admin.action(description="Move selected lessons back to draft", permissions=["change"])
    def unpublish_lessons(self, request, queryset):
        count = queryset.update(is_published=False, updated_at=timezone.now())
        label = "lesson" if count == 1 else "lessons"
        self.message_user(request, f"{count} {label} moved to draft.", messages.SUCCESS)
