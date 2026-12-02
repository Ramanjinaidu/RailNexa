from django.core.management.base import BaseCommand, CommandError
from trains.models import Coach, Berth


class Command(BaseCommand):
    help = "Generate berths for a coach"

    def add_arguments(self, parser):
        parser.add_argument("coach_number", type=str)

    def handle(self, *args, **options):
        coach_number = options["coach_number"]

        try:
            coach = Coach.objects.get(coach_number=coach_number)
        except Coach.DoesNotExist:
            raise CommandError(
                f"Coach '{coach_number}' does not exist."
            )

        berth_types = [
            "LB",
            "MB",
            "UB",
            "LB",
            "MB",
            "UB",
            "SU",
            "SL",
        ]

        for berth_number in range(1, 73):
            berth_type = berth_types[(berth_number - 1) % 8]

            Berth.objects.get_or_create(
                coach=coach,
                berth_number=berth_number,
                defaults={
                    "berth_type": berth_type
                }
            )

        self.stdout.write(
            self.style.SUCCESS(
                f"72 berths generated successfully for {coach_number}."
            )
        )