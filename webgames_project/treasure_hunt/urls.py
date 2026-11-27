from django.urls import path
from . import views

app_name = "treasure_hunt"

urlpatterns = [
    path("gallery/<str:join_code>/", views.student_gallery, name="student_gallery"),
    path("report/<str:join_code>/save/", views.save_report, name="save_report"),
    path("teacher/<str:join_code>/", views.teacher_monitor, name="teacher_monitor"),
    path("teacher/<str:join_code>/export/", views.export_reports, name="export_reports"),
]
