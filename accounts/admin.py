from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.db.models import Count
from django.urls import reverse
from django.utils.html import format_html

from .models import User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    """Manage platform users and jump to the courses each learner has joined."""

    list_display = BaseUserAdmin.list_display + ("enrollments_total",)

    def get_queryset(self, request):
        return (
            super()
            .get_queryset(request)
            .annotate(_enrollments_total=Count("enrollments"))
        )

    @admin.display(description="Enrollments", ordering="_enrollments_total")
    def enrollments_total(self, obj):
        url = (
            reverse("admin:learning_enrollment_changelist")
            + f"?user__id__exact={obj.pk}"
        )
        return format_html('<a href="{}">{}</a>', url, obj._enrollments_total)
