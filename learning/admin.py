from django.contrib import admin

from .models import Enrollment


@admin.register(Enrollment)
class EnrollmentAdmin(admin.ModelAdmin):
    list_display = ("user", "course", "enrolled_at")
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
