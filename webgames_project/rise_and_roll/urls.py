from django.urls import path

from . import views

app_name = "rise_and_roll"

urlpatterns = [
    path("<slug:join_code>/teams/", views.teams, name="teams"),
    path("<slug:join_code>/play/", views.student, name="student"),
    path("<slug:join_code>/monitor/", views.monitor, name="monitor"),
    path("<slug:join_code>/monitor/export/", views.export_reports, name="export_reports"),
    path("<slug:join_code>/monitor/<int:team_id>/", views.monitor, name="team_detail"),
]
