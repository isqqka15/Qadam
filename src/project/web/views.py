from django.shortcuts import render

from project.route import (
    PLACE_VISIT_MINUTES,
    calculate_route,
    suggest_best_removal,
)
from project.web.forms import RouteForm


PLACE_THEMES = {
    "Зал домбры": "Музыка",
    "Мастерская орнамента": "Ремёсла",
    "Фотогалерея": "История",
}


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
        },
    )
