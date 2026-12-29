from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_GET

from courses.models import Course


@require_GET
def home(request):
    """Public landing page with a preview of recently published courses."""
    courses = Course.objects.published().select_related("instructor")[:6]
    return render(request, "core/home.html", {"courses": courses})


@require_GET
def health_check(request):
    """Lightweight endpoint used by smoke tests and local monitoring."""
    return JsonResponse({"status": "ok"})
