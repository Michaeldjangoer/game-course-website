from django.urls import path

from . import views

app_name = "learning"

urlpatterns = [
    path("my-courses/", views.my_courses, name="my_courses"),
    path("enroll/<slug:slug>/", views.enroll, name="enroll"),
]
