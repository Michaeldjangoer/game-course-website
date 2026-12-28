from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_GET


@require_GET
def home(request):
    """Temporary landing page while the public site is under construction."""
    return render(request, "core/home.html")


@require_GET
def health_check(request):
    """Lightweight endpoint used by smoke tests and local monitoring."""
    return JsonResponse({"status": "ok"})
