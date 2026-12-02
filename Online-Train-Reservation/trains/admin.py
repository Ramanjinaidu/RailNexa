from django.contrib import admin

from .models import (
    Station,
    CoachClass,
    Train,
    TrainSchedule,
    Booking,
    ScheduleClassAvailability,
    Coach,
    Berth,
    Passenger,
    Reservation,
)


@admin.register(Station)
class StationAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "city", "state")
    ordering = ("name",)


@admin.register(CoachClass)
class CoachClassAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "description")
    ordering = ("name",)


@admin.register(Train)
class TrainAdmin(admin.ModelAdmin):
    list_display = ("train_number", "name", "train_type")
    ordering = ("train_number",)


@admin.register(TrainSchedule)
class TrainScheduleAdmin(admin.ModelAdmin):
    list_display = (
        "train",
        "source",
        "destination",
        "departure_date",
        "departure_time",
        "arrival_date",
        "arrival_time",
    )
    ordering = ("departure_date", "departure_time")


@admin.register(ScheduleClassAvailability)
class ScheduleClassAvailabilityAdmin(admin.ModelAdmin):
    list_display = (
        "schedule",
        "coach_class",
        "base_fare",
        "rac_limit",
        "waiting_list_limit",
        "booking_open",
    )
    list_filter = ("coach_class", "booking_open")
    ordering = ("schedule", "coach_class")


@admin.register(Coach)
class CoachAdmin(admin.ModelAdmin):
    list_display = ("train", "coach_number", "coach_class")
    ordering = ("train", "coach_number")


@admin.register(Berth)
class BerthAdmin(admin.ModelAdmin):
    list_display = ("coach", "berth_number", "berth_type")
    ordering = ("coach", "berth_number")


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = (
        "booking_reference",
        "schedule",
        "quota",
        "booking_status",
        "payment_status",
        "total_fare",
        "created_at",
    )
    list_filter = ("quota", "booking_status", "payment_status")
    ordering = ("-created_at",)


@admin.register(Passenger)
class PassengerAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "age",
        "gender",
        "berth_preference",
        "booking",
    )
    list_filter = ("gender", "berth_preference")
    ordering = ("name",)


@admin.register(Reservation)
class ReservationAdmin(admin.ModelAdmin):
    list_display = (
        "passenger",
        "booking",
        "schedule",
        "coach",
        "berth",
        "status",
    )
    list_filter = ("status",)