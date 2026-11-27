from django.urls import path

from . import adventure_builder, views


app_name = "creator"


urlpatterns = [
    path("", views.creator_dashboard, name="dashboard"),
    path("adventure/<int:pk>/publish/", adventure_builder.adventure_publish, name="adventure_publish"),
    path("adventure/<int:pk>/weights/new/", adventure_builder.weight_editor, name="adventure_weight_create"),
    path("adventure/<int:pk>/weights/<int:weight_pk>/edit/", adventure_builder.weight_editor, name="adventure_weight_edit"),
    path("adventure/<int:pk>/weights/<int:weight_pk>/remove/", adventure_builder.weight_remove, name="adventure_weight_remove"),
    path("adventure/<int:pk>/characters/new/", adventure_builder.character_editor, name="adventure_character_create"),
    path("adventure/<int:pk>/characters/<int:character_pk>/edit/", adventure_builder.character_editor, name="adventure_character_edit"),
    path("adventure/<int:pk>/stations/new/", adventure_builder.station_editor, name="station_create"),
    path("adventure/<int:pk>/stations/<int:station_pk>/edit/", adventure_builder.station_editor, name="station_edit"),
    path("adventure/<int:pk>/stations/<int:station_pk>/choices/new/", adventure_builder.choice_editor, name="choice_create"),
    path("adventure/<int:pk>/stations/<int:station_pk>/choices/<int:choice_pk>/edit/", adventure_builder.choice_editor, name="choice_edit"),
    path("adventure/<int:pk>/stations/<int:station_pk>/choices/<int:choice_pk>/weights/new/", adventure_builder.choice_weight_editor, name="choice_weight_create"),
    path("adventure/<int:pk>/stations/<int:station_pk>/choices/<int:choice_pk>/weights/<int:effect_pk>/edit/", adventure_builder.choice_weight_editor, name="choice_weight_edit"),
    path("adventure/<int:pk>/stations/<int:station_pk>/choices/<int:choice_pk>/weights/<int:effect_pk>/remove/", adventure_builder.choice_weight_remove, name="choice_weight_remove"),
    path("adventure/<int:pk>/stations/<int:station_pk>/routes/new/", adventure_builder.route_editor, name="route_create"),
    path("adventure/<int:pk>/stations/<int:station_pk>/routes/<int:route_pk>/edit/", adventure_builder.route_editor, name="route_edit"),
    path("adventure/<int:pk>/stations/<int:station_pk>/routes/<int:route_pk>/remove/", adventure_builder.route_remove, name="route_remove"),
    path("adventure/<int:pk>/stations/<int:station_pk>/routes/<int:route_pk>/weights/new/", adventure_builder.route_weight_editor, name="route_weight_create"),
    path("adventure/<int:pk>/stations/<int:station_pk>/routes/<int:route_pk>/weights/<int:condition_pk>/edit/", adventure_builder.route_weight_editor, name="route_weight_edit"),
    path("adventure/<int:pk>/stations/<int:station_pk>/routes/<int:route_pk>/weights/<int:condition_pk>/remove/", adventure_builder.route_weight_remove, name="route_weight_remove"),
    path("role-play/<int:pk>/publish/", views.role_play_publish, name="role_play_publish"),
    path("role-play/<int:pk>/roles/new/", views.role_card_create, name="role_card_create"),
    path("role-play/<int:pk>/roles/<int:role_pk>/edit/", views.role_card_edit, name="role_card_edit"),
    path("treasure-hunt/<int:pk>/publish/", views.treasure_hunt_publish, name="treasure_hunt_publish"),
    path("treasure-hunt/<int:pk>/exhibits/new/", views.exhibit_create, name="exhibit_create"),
    path("treasure-hunt/<int:pk>/exhibits/<int:exhibit_pk>/edit/", views.exhibit_edit, name="exhibit_edit"),
    path("treasure-hunt/<int:pk>/exhibits/<int:exhibit_pk>/sections/new/", views.exhibit_section_create, name="exhibit_section_create"),
    path("treasure-hunt/<int:pk>/exhibits/<int:exhibit_pk>/sections/<int:section_pk>/edit/", views.exhibit_section_edit, name="exhibit_section_edit"),
    path("treasure-hunt/<int:pk>/exhibits/<int:exhibit_pk>/sections/<int:section_pk>/remove/", views.exhibit_section_remove, name="exhibit_section_remove"),
    path("treasure-hunt/<int:pk>/questions/new/", views.report_question_create, name="report_question_create"),
    path("treasure-hunt/<int:pk>/questions/<int:question_pk>/edit/", views.report_question_edit, name="report_question_edit"),
    path("<slug:kind>/new/", views.content_create, name="create"),
    path("<slug:kind>/<int:pk>/edit/", views.content_edit, name="edit"),
    path("<slug:kind>/<int:pk>/delete/", views.content_delete, name="delete"),
]
