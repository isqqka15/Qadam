import os

from django.shortcuts import render

from project.route import (
    PLACE_VISIT_MINUTES,
    calculate_route,
    suggest_best_removal,
)
from project.web.forms import RouteForm
from project.web.taraz import (
    TARAZ_PLACES,
    TransitRouteError,
    get_public_transport_routes,
)


PLACE_THEMES = {
    "Зал домбры": "Музыка",
    "Мастерская орнамента": "Ремёсла",
    "Фотогалерея": "История",
}


def home(request):
    return render(request, "home.html", {"current_page": "home"})


def route_planner(request):
    form = RouteForm(request.POST if request.method == "POST" else None)
    result = None
    suggestion = None
    applied_suggestion = None
    empty_selection = False

    if request.method == "POST" and form.is_valid():
        selected_places = form.cleaned_data["places"]
        limit_minutes = form.cleaned_data["limit_minutes"]

        if not selected_places:
            empty_selection = True
        elif request.POST.get("action") == "apply_suggestion":
            applied_suggestion = suggest_best_removal(
                selected_places,
                limit_minutes,
            )
            if applied_suggestion is not None:
                result = applied_suggestion["after"]
                form = RouteForm(
                    initial={
                        "places": result["selected_places"],
                        "limit_minutes": limit_minutes,
                    }
                )
            else:
                result = calculate_route(selected_places, limit_minutes)
        else:
            result = calculate_route(selected_places, limit_minutes)
            if not result["fits_limit"]:
                suggestion = suggest_best_removal(selected_places, limit_minutes)

    places = [
        {
            "name": name,
            "theme": PLACE_THEMES[name],
            "minutes": minutes,
        }
        for name, minutes in PLACE_VISIT_MINUTES.items()
    ]

    return render(
        request,
        "route.html",
        {
            "form": form,
            "places": places,
            "selected_places": form["places"].value() or [],
            "result": result,
            "suggestion": suggestion,
            "applied_suggestion": applied_suggestion,
            "empty_selection": empty_selection,
            "current_page": "route_planner",
        },
    )


def taraz_map(request):
    start_id = request.GET.get("start", "mart")
    destination_id = request.GET.get("destination", "park")
    api_key = os.environ.get("TWOGIS_API_KEY", "").strip()
    route_options = []
    route_error = None

    if request.GET.get("show_route") == "1":
        if start_id not in TARAZ_PLACES or destination_id not in TARAZ_PLACES:
            route_error = "Выберите начальную и конечную точки из списка."
        elif start_id == destination_id:
            route_error = "Начальная и конечная точки должны различаться."
        else:
            if not api_key:
                route_error = (
                    "Для построения вариантов общественного транспорта нужен "
                    "demo-ключ 2GIS. Задайте его в переменной TWOGIS_API_KEY "
                    "и перезапустите Django."
                )
            else:
                try:
                    route_options = get_public_transport_routes(
                        TARAZ_PLACES[start_id],
                        TARAZ_PLACES[destination_id],
                        api_key,
                    )
                except TransitRouteError as error:
                    route_error = str(error)
                else:
                    if not route_options:
                        route_error = (
                            "2GIS не вернул варианты для этих точек. "
                            "Возможно, здесь нет покрытия общественного транспорта."
                        )

    return render(
        request,
        "taraz_map.html",
        {
            "places": list(TARAZ_PLACES.values()),
            "start_id": start_id,
            "destination_id": destination_id,
            "route_options": route_options,
            "route_error": route_error,
            "api_key_configured": bool(api_key),
            "route_requested": request.GET.get("show_route") == "1",
            "current_page": "taraz_map",
        },
    )
