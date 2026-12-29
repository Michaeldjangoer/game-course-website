from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q
from django.http import Http404, HttpResponse, StreamingHttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST, require_safe

from courses.models import Course

from .models import Enrollment, Lesson
from .streaming import (
    RangeNotSatisfiable,
    file_size_of,
    iter_file_range,
    make_stream_token,
    parse_byte_range,
    read_stream_token,
    video_content_type,
)

STREAM_FORBIDDEN_MESSAGE = (
    "This playback link is not valid for your account. Open the lesson again to continue."
)
NOT_ENROLLED_MESSAGE = "Enroll in this course to play its lessons."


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
        .annotate(
            published_lesson_count=Count(
                "course__lessons",
                filter=Q(course__lessons__is_published=True),
            )
        )
    )
    return render(request, "learning/my_courses.html", {"enrollments": enrollments})


@login_required
def lesson_detail(request, course_slug, lesson_slug):
    """Play one published lesson for an enrolled learner."""
    course = get_object_or_404(
        Course.objects.published().select_related("instructor"),
        slug=course_slug,
    )
    lesson = get_object_or_404(
        Lesson.objects.published().select_related("course"),
        course=course,
        slug=lesson_slug,
    )

    if not Enrollment.objects.filter(user=request.user, course=course).exists():
        messages.info(request, NOT_ENROLLED_MESSAGE)
        return redirect(course.get_absolute_url())

    lessons = list(Lesson.objects.published().filter(course=course))
    lesson_ids = [item.pk for item in lessons]
    index = lesson_ids.index(lesson.pk)
    previous_lesson = lessons[index - 1] if index > 0 else None
    next_lesson = lessons[index + 1] if index < len(lessons) - 1 else None

    stream_query = urlencode({"token": make_stream_token(request.user, lesson)})
    stream_url = (
        reverse(
            "learning:lesson_stream",
            kwargs={"course_slug": course.slug, "lesson_slug": lesson.slug},
        )
        + f"?{stream_query}"
    )

    return render(
        request,
        "learning/lesson_detail.html",
        {
            "course": course,
            "lesson": lesson,
            "lessons": lessons,
            "lesson_number": index + 1,
            "lesson_total": len(lessons),
            "previous_lesson": previous_lesson,
            "next_lesson": next_lesson,
            "stream_url": stream_url,
            "video_type": video_content_type(lesson.video_file.name),
        },
    )


def _plain_forbidden(message: str) -> HttpResponse:
    return HttpResponse(
        message,
        status=403,
        content_type="text/plain; charset=utf-8",
    )


@require_safe
def lesson_stream(request, course_slug, lesson_slug):
    """Stream a lesson video after checking login, token, and enrollment.

    Supports a single byte range so the browser can seek, and marks every
    response as private and non-cacheable.
    """
    lesson = get_object_or_404(
        Lesson.objects.published().select_related("course"),
        slug=lesson_slug,
        course__slug=course_slug,
        course__status=Course.Status.PUBLISHED,
    )

    if not request.user.is_authenticated:
        return _plain_forbidden("Sign in to play this lesson.")

    token_payload = read_stream_token(request.GET.get("token", ""))
    if token_payload != (request.user.pk, lesson.pk):
        return _plain_forbidden(STREAM_FORBIDDEN_MESSAGE)

    if not Enrollment.objects.filter(user=request.user, course=lesson.course).exists():
        return _plain_forbidden(NOT_ENROLLED_MESSAGE)

    if not lesson.video_file:
        raise Http404("This lesson has no video file.")

    try:
        file_handle = lesson.video_file.storage.open(lesson.video_file.name, "rb")
    except FileNotFoundError as exc:
        raise Http404("This lesson video is not available.") from exc

    file_size = file_size_of(file_handle)

    try:
        byte_range = parse_byte_range(request.headers.get("Range"), file_size)
    except RangeNotSatisfiable:
        file_handle.close()
        response = HttpResponse(status=416)
        response["Content-Range"] = f"bytes */{file_size}"
        response["Accept-Ranges"] = "bytes"
        return response

    if byte_range is None:
        start = 0
        end = file_size - 1
        status = 200
    else:
        start, end = byte_range
        status = 206

    length = max(end - start + 1, 0)
    suffix = lesson.video_file.name[lesson.video_file.name.rfind(".") :]
    if not suffix.startswith("."):
        suffix = ""

    headers = {
        "Content-Length": str(length),
        "Accept-Ranges": "bytes",
        "Content-Disposition": f'inline; filename="lesson-{lesson.pk}{suffix}"',
        "Cache-Control": "private, no-store, max-age=0",
        "X-Content-Type-Options": "nosniff",
    }
    if status == 206:
        headers["Content-Range"] = f"bytes {start}-{end}/{file_size}"

    content_type = video_content_type(lesson.video_file.name)

    if request.method == "HEAD":
        file_handle.close()
        response = HttpResponse(status=status, content_type=content_type)
        for header, value in headers.items():
            response[header] = value
        return response

    response = StreamingHttpResponse(
        iter_file_range(file_handle, start, length),
        status=status,
        content_type=content_type,
    )
    for header, value in headers.items():
        response[header] = value
    return response
