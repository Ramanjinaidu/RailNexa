from datetime import timedelta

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
    BerthAllocation,
)


def get_class_availability_numbers(schedule, availability):
    coach_class = availability.coach_class

    total_berths = Berth.objects.filter(
        coach__train=schedule.train,
        coach__coach_class=coach_class
    ).count()

    confirmed_bookings = BerthAllocation.objects.filter(
        schedule=schedule,
        berth__coach__train=schedule.train,
        berth__coach__coach_class=coach_class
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

    return {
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


def get_class_options_for_schedule(schedule):
    start_date = schedule.departure_date
    end_date = start_date + timedelta(days=3)

    nearby_schedules = list(
        TrainSchedule.objects.filter(
            train=schedule.train,
            source=schedule.source,
            destination=schedule.destination,
            departure_date__range=(start_date, end_date)
        ).select_related(
            "train",
            "source",
            "destination"
        )
    )

    schedules_by_date = {
        item.departure_date: item
        for item in nearby_schedules
    }

    base_availability_records = (
        ScheduleClassAvailability.objects
        .filter(schedule=schedule)
        .select_related("coach_class")
        .order_by("coach_class__name")
    )

    availability_records = (
        ScheduleClassAvailability.objects
        .filter(schedule__in=nearby_schedules)
        .select_related("coach_class")
    )

    availability_lookup = {
        (item.schedule_id, item.coach_class_id): item
        for item in availability_records
    }

    class_options = []

    for base_availability in base_availability_records:
        coach_class = base_availability.coach_class
        date_options = []

        for day_offset in range(4):
            journey_date = start_date + timedelta(days=day_offset)

            date_schedule = schedules_by_date.get(journey_date)

            if not date_schedule:
                date_options.append(
                    {
                        "journey_date": journey_date,
                        "is_scheduled": False,
                    }
                )
                continue

            date_availability = availability_lookup.get(
                (date_schedule.id, coach_class.id)
            )

            if not date_availability:
                date_options.append(
                    {
                        "journey_date": journey_date,
                        "is_scheduled": False,
                    }
                )
                continue

            availability_numbers = get_class_availability_numbers(
                date_schedule,
                date_availability
            )

            is_bookable = (
                date_availability.booking_open
                and (
                    availability_numbers["confirmed_available"] > 0
                    or availability_numbers["rac_available"] > 0
                    or availability_numbers["waiting_list_available"] > 0
                )
            )

            date_options.append(
                {
                    "journey_date": journey_date,
                    "schedule_id": date_schedule.id,
                    "is_scheduled": True,
                    "is_bookable": is_bookable,
                    "booking_open": date_availability.booking_open,
                    "base_fare": date_availability.base_fare,
                    "confirmed_available": (
                        availability_numbers["confirmed_available"]
                    ),
                    "rac_available": (
                        availability_numbers["rac_available"]
                    ),
                    "waiting_list_available": (
                        availability_numbers["waiting_list_available"]
                    ),
                }
            )

        class_options.append(
            {
                "coach_class": coach_class,
                "date_options": date_options,
            }
        )

    return class_options



def get_reservation_allocation(
    schedule,
    coach_class,
    availability,
    berth_preference
):
    allocated_berth_ids = (
        BerthAllocation.objects
        .filter(
            schedule=schedule,
            berth__coach__train=schedule.train,
            berth__coach__coach_class=coach_class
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
        .exclude(id__in=allocated_berth_ids)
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
    coach_classes = CoachClass.objects.all().order_by("name")

    selected_class = request.GET.get("travel_class", "")
    selected_quota = request.GET.get("quota", "GN")
    selected_concession = request.GET.get("concession", "NONE")
    sort_by = request.GET.get("sort_by", "departure")

    source = request.GET.get("from_station", "")
    destination = request.GET.get("to_station", "")
    travel_date = request.GET.get("journey_date", "")

    # These are the quota options currently supported by
    # the existing Booking model.
    quota_options = [
        ("GN", "General"),
        ("LD", "Ladies"),
        ("TQ", "Tatkal"),
    ]

    # Display options only for now. Eligibility and fare
    # concessions must be validated before booking.
    concession_options = [
        ("NONE", "None"),
        ("PWD", "Person with Disability"),
        ("SENIOR", "Senior Citizen"),
        ("RAILWAY_PASS", "Railway Pass"),
        ("JOURNALIST", "Journalist"),
    ]

    if source and destination and travel_date:
        schedules = list(
            TrainSchedule.objects.select_related(
                "train",
                "source",
                "destination"
            ).filter(
                source_id=source,
                destination_id=destination,
                departure_date=travel_date
            )
        )

        for schedule in schedules:
            class_options = get_class_options_for_schedule(schedule)

            if selected_class:
                class_options = [
                    option for option in class_options
                    if str(option["coach_class"].id) == selected_class
                ]

            schedule.class_options = class_options

        if sort_by == "departure":
            schedules.sort(
                key=lambda item: (item.departure_date, item.departure_time)
            )
        elif sort_by == "arrival":
            schedules.sort(
            key=lambda item: (item.arrival_date, item.arrival_time)
        )

    return render(
        request,
        "trains/search.html",
        {
            "schedules": schedules,
            "stations": stations,
            "coach_classes": coach_classes,
            "selected_class": selected_class,
            "selected_quota": selected_quota,
            "selected_concession": selected_concession,
            "quota_options": quota_options,
            "concession_options": concession_options,
            "sort_by": sort_by,
            "source": source,
            "destination": destination,
            "travel_date": travel_date,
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

                reservation = Reservation.objects.create(
                    booking=booking,
                    schedule=schedule,
                    passenger=passenger,
                    coach_class=coach_class,
                    coach=coach,
                    berth=berth,
                    status=status
                )
                if status == "CNF":
                    BerthAllocation.objects.create(
                        schedule=schedule,
                        berth=berth,
                        reservation=reservation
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