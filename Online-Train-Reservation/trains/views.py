from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404, redirect, render

from .models import (
    TrainSchedule,
    Station,
    CoachClass,
    ScheduleClassAvailability,
    Coach,
    Berth,
    Passenger,
    Reservation,
    Booking,
)


def get_class_availability_summary(schedule):
    availability_records = (
        ScheduleClassAvailability.objects
        .filter(schedule=schedule)
        .select_related("coach_class")
        .order_by("coach_class__name")
    )

    class_options = []

    for availability in availability_records:
        coach_class = availability.coach_class

        total_berths = Berth.objects.filter(
            coach__train=schedule.train,
            coach__coach_class=coach_class
        ).count()

        confirmed_bookings = Reservation.objects.filter(
            schedule=schedule,
            coach_class=coach_class,
            status="CNF"
        ).count()

        rac_bookings = Reservation.objects.filter(
            schedule=schedule,
            coach_class=coach_class,
            status="RAC"
        ).count()

        waiting_list_bookings = Reservation.objects.filter(
            schedule=schedule,
            coach_class=coach_class,
            status="WL"
        ).count()

        class_options.append(
            {
                "coach_class": coach_class,
                "base_fare": availability.base_fare,
                "booking_open": availability.booking_open,
                "confirmed_available": max(
                    total_berths - confirmed_bookings,
                    0
                ),
                "rac_available": max(
                    availability.rac_limit - rac_bookings,
                    0
                ),
                "waiting_list_available": max(
                    availability.waiting_list_limit
                    - waiting_list_bookings,
                    0
                ),
            }
        )

    return class_options


def get_reservation_allocation(
    schedule,
    coach_class,
    availability,
    berth_preference
):
    booked_berth_ids = (
        Reservation.objects
        .select_for_update()
        .filter(
            schedule=schedule,
            status="CNF",
            berth__isnull=False
        )
        .values_list("berth_id", flat=True)
    )

    available_berths = (
        Berth.objects
        .select_related("coach")
        .filter(
            coach__train=schedule.train,
            coach__coach_class=coach_class
        )
        .exclude(id__in=booked_berth_ids)
        .order_by("coach__coach_number", "berth_number")
    )

    allocated_berth = None

    if berth_preference != "NP":
        allocated_berth = available_berths.filter(
            berth_type=berth_preference
        ).first()

    if not allocated_berth:
        allocated_berth = available_berths.first()

    if allocated_berth:
        return "CNF", allocated_berth.coach, allocated_berth

    rac_count = Reservation.objects.filter(
        schedule=schedule,
        coach_class=coach_class,
        status="RAC"
    ).count()

    if rac_count < availability.rac_limit:
        return "RAC", None, None

    waiting_list_count = Reservation.objects.filter(
        schedule=schedule,
        coach_class=coach_class,
        status="WL"
    ).count()

    if waiting_list_count < availability.waiting_list_limit:
        return "WL", None, None

    return None, None, None


def search_trains(request):
    schedules = []
    stations = Station.objects.all().order_by("name")

    if request.method == "GET":
        source = request.GET.get("from_station")
        destination = request.GET.get("to_station")
        travel_date = request.GET.get("journey_date")

        if source and destination and travel_date:
            schedules = list(
                TrainSchedule.objects
                .select_related(
                    "train",
                    "source",
                    "destination"
                )
                .filter(
                    source_id=source,
                    destination_id=destination,
                    departure_date=travel_date
                )
            )

            for schedule in schedules:
                schedule.class_options = (
                    get_class_availability_summary(schedule)
                )

    return render(
        request,
        "trains/search.html",
        {
            "schedules": schedules,
            "stations": stations
        }
    )


def train_details(request, schedule_id):
    schedule = get_object_or_404(
        TrainSchedule.objects.select_related(
            "train",
            "source",
            "destination"
        ),
        id=schedule_id
    )

    coach_classes = (
        schedule.train.coaches
        .select_related("coach_class")
        .values(
            "coach_class__id",
            "coach_class__name",
            "coach_class__code",
            "coach_class__description"
        )
        .distinct()
    )

    return render(
        request,
        "trains/details.html",
        {
            "schedule": schedule,
            "coach_classes": coach_classes
        }
    )


def class_selection(request, schedule_id, class_id):
    schedule = get_object_or_404(
        TrainSchedule.objects.select_related(
            "train",
            "source",
            "destination"
        ),
        id=schedule_id
    )

    coach_class = get_object_or_404(
        CoachClass.objects.filter(
            id=class_id,
            coaches__train=schedule.train
        ).distinct()
    )

    availability = ScheduleClassAvailability.objects.filter(
        schedule=schedule,
        coach_class=coach_class
    ).first()

    context = {
        "schedule": schedule,
        "coach_class": coach_class,
        "availability": availability,
    }

    if not availability or not availability.booking_open:
        context["error"] = (
            "Booking is currently unavailable for this travel class."
        )
        return render(
            request,
            "trains/class_selection.html",
            context
        )

    if request.method == "POST":
        passenger_name = request.POST.get(
            "passenger_name",
            ""
        ).strip()

        passenger_age = request.POST.get("passenger_age")

        passenger_gender = request.POST.get(
            "passenger_gender"
        )

        berth_preference = request.POST.get(
            "berth_preference",
            "NP"
        )

        if not passenger_name or len(passenger_name) > 15:
            context["error"] = (
                "Enter a passenger name between 1 and 15 characters."
            )
            return render(
                request,
                "trains/class_selection.html",
                context
            )

        try:
            passenger_age = int(passenger_age)

            if passenger_age < 1 or passenger_age > 120:
                raise ValueError

        except (TypeError, ValueError):
            context["error"] = (
                "Enter a valid passenger age between 1 and 120."
            )
            return render(
                request,
                "trains/class_selection.html",
                context
            )

        valid_genders = {"M", "F", "O"}

        valid_preferences = {
            "NP",
            "LB",
            "MB",
            "UB",
            "SL",
            "SU",
        }

        if passenger_gender not in valid_genders:
            context["error"] = "Select a valid gender."
            return render(
                request,
                "trains/class_selection.html",
                context
            )

        if berth_preference not in valid_preferences:
            context["error"] = "Select a valid berth preference."
            return render(
                request,
                "trains/class_selection.html",
                context
            )

        try:
            with transaction.atomic():
                locked_availability = (
                    ScheduleClassAvailability.objects
                    .select_for_update()
                    .get(
                        schedule=schedule,
                        coach_class=coach_class,
                        booking_open=True
                    )
                )

                status, coach, berth = get_reservation_allocation(
                    schedule,
                    coach_class,
                    locked_availability,
                    berth_preference
                )

                if not status:
                    context["error"] = (
                        "No confirmed, RAC, or waiting-list "
                        "accommodation is currently available."
                    )
                    return render(
                        request,
                        "trains/class_selection.html",
                        context
                    )

                booking = Booking.objects.create(
                    schedule=schedule,
                    quota="GN",
                    booking_status="ACTIVE",
                    payment_status="PAID",
                    total_fare=locked_availability.base_fare
                )

                passenger = Passenger.objects.create(
                    booking=booking,
                    name=passenger_name,
                    age=passenger_age,
                    gender=passenger_gender,
                    berth_preference=berth_preference
                )

                Reservation.objects.create(
                    booking=booking,
                    schedule=schedule,
                    passenger=passenger,
                    coach_class=coach_class,
                    coach=coach,
                    berth=berth,
                    status=status
                )

        except IntegrityError:
            context["error"] = (
                "Availability changed while booking. "
                "Please try again."
            )
            return render(
                request,
                "trains/class_selection.html",
                context
            )

        return redirect(
            "booking_confirmation",
            booking_reference=booking.booking_reference
        )

    return render(
        request,
        "trains/class_selection.html",
        context
    )


def coach_selection(request, schedule_id, class_id):
    schedule = get_object_or_404(
        TrainSchedule.objects.select_related(
            "train",
            "source",
            "destination"
        ),
        id=schedule_id
    )

    coach_class = get_object_or_404(
        CoachClass.objects.filter(
            id=class_id,
            coaches__train=schedule.train
        ).distinct()
    )

    coaches = coach_class.coaches.filter(
        train=schedule.train
    ).order_by("coach_number")

    return render(
        request,
        "trains/coach_selection.html",
        {
            "schedule": schedule,
            "coach_class": coach_class,
            "coaches": coaches
        }
    )


def berth_selection(request, schedule_id, class_id, coach_id):
    schedule = get_object_or_404(
        TrainSchedule.objects.select_related(
            "train",
            "source",
            "destination"
        ),
        id=schedule_id
    )

    coach_class = get_object_or_404(
        CoachClass.objects.filter(
            id=class_id,
            coaches__train=schedule.train
        ).distinct()
    )

    coach = get_object_or_404(
        Coach,
        id=coach_id,
        train=schedule.train,
        coach_class=coach_class
    )

    berths = coach.berths.all().order_by("berth_number")

    booked_berth_ids = Reservation.objects.filter(
        schedule=schedule,
        coach=coach,
        status="CNF"
    ).values_list(
        "berth_id",
        flat=True
    )

    return render(
        request,
        "trains/berth_selection.html",
        {
            "schedule": schedule,
            "coach_class": coach_class,
            "coach": coach,
            "berths": berths,
            "booked_berth_ids": booked_berth_ids
        }
    )


def passenger_details(
    request,
    schedule_id,
    class_id,
    coach_id,
    berth_id
):
    schedule = get_object_or_404(
        TrainSchedule.objects.select_related(
            "train",
            "source",
            "destination"
        ),
        id=schedule_id
    )

    coach_class = get_object_or_404(
        CoachClass.objects.filter(
            id=class_id,
            coaches__train=schedule.train
        ).distinct()
    )

    coach = get_object_or_404(
        Coach,
        id=coach_id,
        train=schedule.train,
        coach_class=coach_class
    )

    berth = get_object_or_404(
        Berth,
        id=berth_id,
        coach=coach
    )

    if request.method == "POST":
        name = request.POST.get("passenger_name")
        age = request.POST.get("passenger_age")
        gender = request.POST.get("passenger_gender")

        try:
            with transaction.atomic():
                passenger = Passenger.objects.create(
                    name=name,
                    age=age,
                    gender=gender
                )

                Reservation.objects.create(
                    schedule=schedule,
                    passenger=passenger,
                    coach_class=coach_class,
                    coach=coach,
                    berth=berth
                )

        except IntegrityError:
            return render(
                request,
                "trains/passenger_details.html",
                {
                    "schedule": schedule,
                    "coach_class": coach_class,
                    "coach": coach,
                    "berth": berth,
                    "error": (
                        "This berth has already been booked. "
                        "Please select another berth."
                    )
                }
            )

    return render(
        request,
        "trains/passenger_details.html",
        {
            "schedule": schedule,
            "coach_class": coach_class,
            "coach": coach,
            "berth": berth
        }
    )


def booking_confirmation(request, booking_reference):
    booking = get_object_or_404(
        Booking.objects.select_related(
            "schedule__train",
            "schedule__source",
            "schedule__destination"
        ),
        booking_reference=booking_reference
    )

    reservation = (
        booking.reservations
        .select_related(
            "passenger",
            "coach_class",
            "coach",
            "berth"
        )
        .first()
    )

    return render(
        request,
        "trains/booking_confirmation.html",
        {
            "booking": booking,
            "reservation": reservation,
        }
    )