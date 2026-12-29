from django.shortcuts import get_object_or_404, render

from .models import Course


def course_list(request):
    """Show every published course in the public catalog."""
    courses = Course.objects.published().select_related("instructor")
    return render(request, "courses/course_list.html", {"courses": courses})


def course_detail(request, slug):
    """Show a single published course and a few related courses."""
    course = get_object_or_404(
        Course.objects.published().select_related("instructor"),
        slug=slug,
    )
    related_courses = list(
        Course.objects.published()
        .select_related("instructor")
        .exclude(pk=course.pk)[:3]
    )
    is_enrolled = (
        request.user.is_authenticated
        and course.enrollments.filter(user=request.user).exists()
    )
    return render(
        request,
        "courses/course_detail.html",
        {
            "course": course,
            "related_courses": related_courses,
            "is_enrolled": is_enrolled,
        },
    )
