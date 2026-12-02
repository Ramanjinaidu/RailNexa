from django.urls import path
from . import views


urlpatterns = [
    path("search/", views.search_trains, name="search_trains"),
    path("details/<int:schedule_id>/", views.train_details, name="train_details"),
    path(
        "details/<int:schedule_id>/class/<int:class_id>/",
        views.class_selection,
        name="class_selection"
    ),
    path(
        "details/<int:schedule_id>/class/<int:class_id>/coaches/",
        views.coach_selection,
        name="coach_selection"
    ),
    path(
    "details/<int:schedule_id>/class/<int:class_id>/coaches/<int:coach_id>/",
    views.berth_selection,
    name="berth_selection"
    ),
    path(
    "details/<int:schedule_id>/class/<int:class_id>/coaches/<int:coach_id>/berth/<int:berth_id>/",
    views.passenger_details,
    name="passenger_details"
    ),

    path(
        "booking/<str:booking_reference>/confirmation/",
        views.booking_confirmation,
        name="booking_confirmation"
    ),
]