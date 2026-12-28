from django.contrib import admin, messages
from django.utils import timezone
from django.utils.html import format_html

from .models import Course, Instructor


@admin.register(Instructor)
class InstructorAdmin(admin.ModelAdmin):
    list_display = ("name", "role", "updated_at")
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


@admin.register(Course)
class CourseAdmin(admin.ModelAdmin):
    list_display = ("title", "instructor", "level", "price", "status", "updated_at")
    list_display_links = ("title",)
    list_editable = ("status",)
    list_filter = ("status", "level", "instructor")
    search_fields = ("title", "short_description", "instructor__name")
    prepopulated_fields = {"slug": ("title",)}
    autocomplete_fields = ("instructor",)
    readonly_fields = ("cover_preview", "created_at", "updated_at")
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
            "Timestamps",
            {
                "fields": ("created_at", "updated_at"),
            },
        ),
    )
    actions = ("publish_courses", "unpublish_courses")

    def get_queryset(self, request):
        return super().get_queryset(request).select_related("instructor")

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
