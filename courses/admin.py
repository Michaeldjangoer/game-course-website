from django.contrib import admin, messages
from django.db.models import Count, Q
from django.urls import reverse
from django.utils import timezone
from django.utils.html import format_html

from .models import Course, Instructor


@admin.register(Instructor)
class InstructorAdmin(admin.ModelAdmin):
    list_display = ("name", "role", "courses_total", "updated_at")
    search_fields = ("name", "role")
    readonly_fields = ("created_at", "updated_at")
    fieldsets = (
        (
            None,
            {
                "fields": ("name", "role", "bio", "avatar"),
            },
        ),
        (
            "Timestamps",
            {
                "fields": ("created_at", "updated_at"),
            },
        ),
    )

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(_courses_total=Count("courses"))

    @admin.display(description="Courses", ordering="_courses_total")
    def courses_total(self, obj):
        url = (
            reverse("admin:courses_course_changelist")
            + f"?instructor__id__exact={obj.pk}"
        )
        label = f"{obj._courses_total} course" + ("" if obj._courses_total == 1 else "s")
        return format_html('<a href="{}">{}</a>', url, label)


@admin.register(Course)
class CourseAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "instructor",
        "level",
        "price",
        "status",
        "lessons_total",
        "updated_at",
    )
    list_display_links = ("title",)
    list_editable = ("status",)
    list_filter = ("status", "level", "instructor")
    search_fields = ("title", "short_description", "instructor__name")
    prepopulated_fields = {"slug": ("title",)}
    autocomplete_fields = ("instructor",)
    readonly_fields = ("cover_preview", "lessons_overview", "created_at", "updated_at")
    fieldsets = (
        (
            "Course details",
            {
                "fields": (
                    "title",
                    "slug",
                    "instructor",
                    "short_description",
                    "description",
                ),
            },
        ),
        (
            "Cover image",
            {
                "fields": ("cover_image", "cover_preview"),
            },
        ),
        (
            "Pricing and level",
            {
                "fields": ("price", "level"),
            },
        ),
        (
            "Publishing",
            {
                "fields": ("status",),
            },
        ),
        (
            "Lessons",
            {
                "fields": ("lessons_overview",),
                "description": (
                    "Lessons are managed separately so each one keeps its own video "
                    "and publishing state."
                ),
            },
        ),
        (
            "Timestamps",
            {
                "fields": ("created_at", "updated_at"),
            },
        ),
    )
    actions = ("publish_courses", "unpublish_courses")

    def get_queryset(self, request):
        return (
            super()
            .get_queryset(request)
            .select_related("instructor")
            .annotate(
                _lessons_total=Count("lessons"),
                _lessons_published=Count(
                    "lessons", filter=Q(lessons__is_published=True)
                ),
            )
        )

    @admin.display(description="Lessons", ordering="_lessons_total")
    def lessons_total(self, obj):
        if obj._lessons_total == 0:
            url = reverse("admin:learning_lesson_add") + f"?course={obj.pk}"
            return format_html('<a href="{}">Add first lesson</a>', url)
        url = (
            reverse("admin:learning_lesson_changelist")
            + f"?course__id__exact={obj.pk}"
        )
        label = f"{obj._lessons_published} of {obj._lessons_total} published"
        return format_html('<a href="{}">{}</a>', url, label)

    @admin.display(description="Lessons")
    def lessons_overview(self, obj):
        if not obj or not obj.pk:
            return (
                "Save the course first, then add lessons with their videos and "
                "publishing state."
            )
        total = obj.lessons.count()
        published = obj.lessons.filter(is_published=True).count()
        list_url = (
            reverse("admin:learning_lesson_changelist")
            + f"?course__id__exact={obj.pk}"
        )
        add_url = reverse("admin:learning_lesson_add") + f"?course={obj.pk}"
        if total == 0:
            summary = "No lessons yet."
        else:
            lesson_word = "lesson" if total == 1 else "lessons"
            summary = f"{total} {lesson_word}, {published} published."
        return format_html(
            "{} <a href=\"{}\">Manage lessons</a> &middot; "
            "<a href=\"{}\">Add a lesson</a>",
            summary,
            list_url,
            add_url,
        )

    @admin.display(description="Cover preview")
    def cover_preview(self, obj):
        if not obj or not obj.cover_image:
            return "No cover image uploaded."
        return format_html(
            '<img src="{}" alt="Course cover preview" '
            'style="max-width: 320px; height: auto; border-radius: 8px;">',
            obj.cover_image.url,
        )

    @admin.action(description="Publish selected courses", permissions=["change"])
    def publish_courses(self, request, queryset):
        count = queryset.update(
            status=Course.Status.PUBLISHED,
            updated_at=timezone.now(),
        )
        label = "course" if count == 1 else "courses"
        self.message_user(request, f"{count} {label} published.", messages.SUCCESS)

    @admin.action(description="Move selected courses back to draft", permissions=["change"])
    def unpublish_courses(self, request, queryset):
        count = queryset.update(
            status=Course.Status.DRAFT,
            updated_at=timezone.now(),
        )
        label = "course" if count == 1 else "courses"
        self.message_user(request, f"{count} {label} moved to draft.", messages.SUCCESS)
