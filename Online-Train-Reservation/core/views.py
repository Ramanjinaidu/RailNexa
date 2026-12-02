from django.shortcuts import render
from trains.models import Station


def home(request):
    stations = Station.objects.all().order_by("name")

    return render(
        request,
        "core/home.html",
        {
            "stations": stations
        }
    )