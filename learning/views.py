from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from courses.models import Course

from .models import Enrollment


@login_required
@require_POST
def enroll(request, slug):
    """Enroll the signed-in learner in a published course, once."""
    course = get_object_or_404(Course.objects.published(), slug=slug)
    _, created = Enrollment.objects.get_or_create(user=request.user, course=course)

    if created:
        messages.success(request, f"You are now enrolled in {course.title}.")
    else:
        messages.info(request, f"You are already enrolled in {course.title}.")

    return redirect(course.get_absolute_url())


@login_required
def my_courses(request):
    """Show the signed-in learner's enrolled, still-published courses."""
    enrollments = (
        Enrollment.objects.filter(
            user=request.user,
            course__status=Course.Status.PUBLISHED,
        )
        .select_related("course", "course__instructor")
    )
    return render(request, "learning/my_courses.html", {"enrollments": enrollments})
