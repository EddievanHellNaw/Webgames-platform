from django.urls import path

from . import views

app_name = "word_heist"

urlpatterns = [
    path("", views.select_activity, name="select"),
    path("<slug:join_code>/crews/", views.teams, name="teams"),
    path("<slug:join_code>/monitor/", views.monitor, name="monitor"),
    path("<slug:join_code>/report.csv", views.export_reports, name="export_reports"),
    path("<slug:join_code>/monitor/<int:match_id>/", views.monitor, name="match_detail"),
    path("<slug:join_code>/play/", views.student, name="student"),
]
