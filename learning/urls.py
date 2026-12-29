from django.urls import path

from . import views

app_name = "learning"

urlpatterns = [
    path("my-courses/", views.my_courses, name="my_courses"),
    path("enroll/<slug:slug>/", views.enroll, name="enroll"),
    path(
        "courses/<slug:course_slug>/lessons/<slug:lesson_slug>/",
        views.lesson_detail,
        name="lesson_detail",
    ),
    path(
        "courses/<slug:course_slug>/lessons/<slug:lesson_slug>/stream/",
        views.lesson_stream,
        name="lesson_stream",
    ),
]
