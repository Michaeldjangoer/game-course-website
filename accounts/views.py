from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.views import LoginView as AuthLoginView
from django.contrib.auth.views import LogoutView as AuthLogoutView
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme

from .forms import LoginForm, RegistrationForm


def _safe_next_url(request) -> str:
    """Return a local redirect target from the request, or an empty string."""
    candidate = request.POST.get("next") or request.GET.get("next") or ""
    if candidate and url_has_allowed_host_and_scheme(
        candidate,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return candidate
    return ""


class LoginView(AuthLoginView):
    template_name = "accounts/login.html"
    authentication_form = LoginForm
    redirect_authenticated_user = True


class LogoutView(AuthLogoutView):
    """Sign the learner out. POST-only, as required by Django 5."""


def register(request):
    """Create an account, sign the learner in, and send them on their way."""
    next_url = _safe_next_url(request)

    if request.user.is_authenticated:
        return redirect(next_url or "learning:my_courses")

    if request.method == "POST":
        form = RegistrationForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user, backend="django.contrib.auth.backends.ModelBackend")
            messages.success(
                request,
                f"Welcome to Levelcraft, {user.username}. Your account is ready.",
            )
            return redirect(next_url or "learning:my_courses")
    else:
        form = RegistrationForm()

    return render(
        request,
        "accounts/register.html",
        {"form": form, "next": next_url},
    )
