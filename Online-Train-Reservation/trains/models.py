
from datetime import datetime
import secrets
from django.core.exceptions import ValidationError
from django.db import models

def generate_booking_reference():
    return "".join(
        str(secrets.randbelow(10))
        for _ in range(10)
    )

class Station(models.Model):
    name = models.CharField(max_length=100)
    code = models.CharField(max_length=10, unique=True)
    city = models.CharField(max_length=100)
    state = models.CharField(max_length=100)

    def __str__(self):
        return f"{self.name} ({self.code})"

class CoachClass(models.Model):
    name = models.CharField(max_length=50)
    code = models.CharField(max_length=10, unique=True)
    description = models.TextField(blank=True)

    class Meta:
        verbose_name = "Coach Class"
        verbose_name_plural = "Coach Classes"

    def __str__(self):
        return f"{self.name} ({self.code})"
    
class Train(models.Model):
    train_number = models.CharField(max_length=10, unique=True)
    name = models.CharField(max_length=100)
    train_type = models.CharField(max_length=50)

    def __str__(self):
        return f"{self.train_number} - {self.name}"


class TrainSchedule(models.Model):
    train = models.ForeignKey(
        Train,
        on_delete=models.CASCADE,
        related_name="schedules"
    )

    source = models.ForeignKey(
        Station,
        on_delete=models.CASCADE,
        related_name="departures"
    )

    destination = models.ForeignKey(
        Station,
        on_delete=models.CASCADE,
        related_name="arrivals"
    )

    departure_date = models.DateField()
    departure_time = models.TimeField()
    
    arrival_date = models.DateField()
    arrival_time = models.TimeField()

    def clean(self):
        if self.source == self.destination:
            raise ValidationError(
                "Source and destination stations cannot be the same."
            )

        departure = datetime.combine(
            self.departure_date,
            self.departure_time
        )

        arrival = datetime.combine(
            self.arrival_date,
            self.arrival_time
        )

        if arrival <= departure:
            raise ValidationError(
                "Arrival date and time must be after departure date and time."
            )

    def __str__(self):
        return (
            f"{self.train.train_number} - "
            f"{self.source.code} to {self.destination.code} - "
            f"{self.departure_date}"
        )
class Booking(models.Model):
    QUOTA_CHOICES = [
        ("GN", "General"),
        ("LD", "Ladies"),
        ("TQ", "Tatkal"),
    ]

    BOOKING_STATUS_CHOICES = [
        ("ACTIVE", "Active"),
        ("CANCELLED", "Cancelled"),
    ]

    PAYMENT_STATUS_CHOICES = [
        ("PENDING", "Pending"),
        ("PAID", "Paid"),
        ("FAILED", "Failed"),
        ("REFUNDED", "Refunded"),
    ]

    booking_reference = models.CharField(
        max_length=10,
        unique=True,
        editable=False
    )

    schedule = models.ForeignKey(
        TrainSchedule,
        on_delete=models.CASCADE,
        related_name="bookings"
    )

    quota = models.CharField(
        max_length=2,
        choices=QUOTA_CHOICES,
        default="GN"
    )

    booking_status = models.CharField(
        max_length=10,
        choices=BOOKING_STATUS_CHOICES,
        default="ACTIVE"
    )

    payment_status = models.CharField(
        max_length=10,
        choices=PAYMENT_STATUS_CHOICES,
        default="PENDING"
    )

    total_fare = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default= 0
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    def save(self, *args, **kwargs):
        if not self.booking_reference:
            reference = generate_booking_reference()

            while Booking.objects.filter(
                booking_reference=reference
            ).exists():
                reference = generate_booking_reference()

            self.booking_reference = reference

        super().save(*args, **kwargs)

    def __str__(self):
        return (
            f"{self.booking_reference} - "
            f"{self.schedule.train.train_number}"
        )
class ScheduleClassAvailability(models.Model):
    schedule = models.ForeignKey(
        TrainSchedule,
        on_delete=models.CASCADE,
        related_name="class_availability"
    )

    coach_class = models.ForeignKey(
        CoachClass,
        on_delete=models.CASCADE,
        related_name="schedule_availability"
    )

    base_fare = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        default=0
    )

    rac_limit = models.PositiveIntegerField(
        default=0
    )

    waiting_list_limit = models.PositiveIntegerField(
        default=0
    )

    booking_open = models.BooleanField(
        default=True
    )

    class Meta:
        verbose_name = "Schedule Class Availability"
        verbose_name_plural = "Schedule Class Availabilities"

        constraints = [
            models.UniqueConstraint(
                fields=["schedule", "coach_class"],
                name="unique_schedule_class_availability"
            )
        ]

    def __str__(self):
        return (
            f"{self.schedule.train.train_number} - "
            f"{self.coach_class.code}"
        )
class Coach(models.Model):
    train = models.ForeignKey(
        Train,
        on_delete=models.CASCADE,
        related_name="coaches"
    )

    coach_class = models.ForeignKey(
        CoachClass,
        on_delete=models.PROTECT,
        related_name="coaches"
    )

    coach_number = models.CharField(max_length=10)

    class Meta:
        verbose_name = "Coach"
        verbose_name_plural = "Coaches"
        constraints = [
            models.UniqueConstraint(
                fields=["train", "coach_number"],
                name="unique_coach_per_train"
            )
        ]

    def __str__(self):
        return f"{self.train.train_number} - {self.coach_number}"

class Berth(models.Model):
    BERTH_TYPES = [
        ("LB", "Lower"),
        ("MB", "Middle"),
        ("UB", "Upper"),
        ("SL", "Side Lower"),
        ("SU", "Side Upper"),
    ]

    coach = models.ForeignKey(
        Coach,
        on_delete=models.CASCADE,
        related_name="berths"
    )

    berth_number = models.PositiveIntegerField()

    berth_type = models.CharField(
        max_length=20,
        choices=BERTH_TYPES
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["coach", "berth_number"],
                name="unique_berth_per_coach"
            )
        ]

    def __str__(self):
        return f"{self.coach.coach_number} - Berth {self.berth_number}"

class Passenger(models.Model):
    
    GENDER_CHOICES = [
        ("M", "Male"),
        ("F", "Female"),
        ("O", "Other"),
    ]
    BERTH_PREFERENCE_CHOICES = [
        ("NP", "No Preference"),
        ("LB", "Lower"),
        ("MB", "Middle"),
        ("UB", "Upper"),
        ("SL", "Side Lower"),
        ("SU", "Side Upper"),
    ]

    booking = models.ForeignKey(
        Booking,
        on_delete=models.CASCADE,
        related_name="passengers",
        null=True,
        blank=True
    )

    name = models.CharField(max_length=100)

    age = models.PositiveIntegerField()

    gender = models.CharField(
        max_length=1,
        choices=GENDER_CHOICES
    )

    berth_preference = models.CharField(
        max_length=2,
        choices=BERTH_PREFERENCE_CHOICES,
        default="NP"
    )

    def __str__(self):
        return f"{self.name} - {self.age}"


class Reservation(models.Model):
    STATUS_CHOICES = [
        ("CNF", "Confirmed"),
        ("RAC", "RAC"),
        ("WL", "Waiting List"),
        ("CAN", "Cancelled"),
    ]

    booking = models.ForeignKey(
        Booking,
        on_delete=models.CASCADE,
        related_name="reservations",
        null=True,
        blank=True
    )

    schedule = models.ForeignKey(
        TrainSchedule,
        on_delete=models.CASCADE,
        related_name="reservations"
    )

    passenger = models.ForeignKey(
        Passenger,
        on_delete=models.CASCADE,
        related_name="reservations"
    )

    coach_class = models.ForeignKey(
        CoachClass,
        on_delete=models.PROTECT,
        related_name="reservations",
        null=True,
        blank=True
    )

    coach = models.ForeignKey(
        Coach,
        on_delete=models.PROTECT,
        related_name="reservations",
        null=True,
        blank=True
    )

    berth = models.ForeignKey(
        Berth,
        on_delete=models.PROTECT,
        related_name="reservations",
        null=True,
        blank=True
    )

    status = models.CharField(
        max_length=3,
        choices=STATUS_CHOICES,
        default="CNF"
    )

    def __str__(self):
        return (
            f"{self.passenger.name} - "
            f"{self.schedule.train.train_number} - "
            f"{self.get_status_display()}"
        )

class BerthAllocation(models.Model):

    schedule = models.ForeignKey(
        TrainSchedule,
        on_delete=models.CASCADE,
        related_name="berth_allocations"
    )

    berth = models.ForeignKey(
        Berth,
        on_delete=models.PROTECT,
        related_name="allocations"
    )

    reservation = models.OneToOneField(
        Reservation,
        on_delete=models.CASCADE,
        related_name="allocation"
    )

    allocated_at = models.DateTimeField(
        auto_now_add=True
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["schedule", "berth"],
                name="unique_schedule_berth_allocation"
            )
        ]

    def __str__(self):
        return (
            f"{self.schedule} - "
            f"{self.berth} - "
            f"{self.reservation.passenger.name}"
        )