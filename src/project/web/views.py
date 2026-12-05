import os

from django.http import JsonResponse
from django.shortcuts import render
from django.template.loader import render_to_string

from project.route import (
    PLACE_VISIT_MINUTES,
    calculate_route,
    suggest_route_alternatives,
)
from project.web.forms import RouteForm
from project.web.taraz import (
    CITY_NAMES,
    CITY_PLACES,
    DEFAULT_ROUTE_ENDPOINTS,
    ROUTE_TRANSPORTS,
    RouteCalculationError,
    get_route_options,
)


PLACE_THEMES = {
    "Зал домбры": "Музыка",
    "Мастерская орнамента": "Ремёсла",
    "Фотогалерея": "История",
    "Гончарная мастерская": "Ремёсла",
    "Площадка народных игр": "Традиции",
    "Чайная с баурсаками": "Гастрономия",
}


def _is_async_request(request):
    return request.headers.get("x-requested-with") == "XMLHttpRequest"


def _async_page_response(request, template_name, context, status, **data):
    payload = {
        "html": render_to_string(template_name, context, request=request),
        "status": status,
    }
    payload.update(data)
    return JsonResponse(payload)


def home(request):
    return render(request, "home.html", {"current_page": "home"})


def route_planner(request):
    form = RouteForm(request.POST if request.method == "POST" else None)
    result = None
    alternatives = []
    applied_alternative = None
    alternative_error = None
    empty_selection = False

    if request.method == "POST" and form.is_valid():
        selected_places = form.cleaned_data["places"]
        limit_minutes = form.cleaned_data["limit_minutes"]

        if not selected_places:
            empty_selection = True
        elif request.POST.get("action") == "apply_alternative":
            alternatives = suggest_route_alternatives(
                selected_places,
                limit_minutes,
            )
            try:
                alternative_index = int(request.POST.get("alternative_index", ""))
            except ValueError:
                alternative_index = -1

            if 0 <= alternative_index < len(alternatives):
                applied_alternative = alternatives[alternative_index]
                result = applied_alternative["after"]
                form = RouteForm(
                    initial={
                        "places": result["selected_places"],
                        "limit_minutes": limit_minutes,
                    }
                )
            else:
                result = calculate_route(selected_places, limit_minutes)
                alternative_error = (
                    "Этот вариант уже недоступен. Проверьте маршрут и выберите "
                    "предложение ещё раз."
                )
        else:
            result = calculate_route(selected_places, limit_minutes)
        if result is not None and not result["fits_limit"]:
            alternatives = suggest_route_alternatives(
                result["selected_places"],
                limit_minutes,
            )

    places = [
        {
            "name": name,
            "theme": PLACE_THEMES[name],
            "minutes": minutes,
        }
        for name, minutes in PLACE_VISIT_MINUTES.items()
    ]
    context = {
        "form": form,
        "places": places,
        "selected_places": form["places"].value() or [],
        "result": result,
        "alternatives": alternatives,
        "applied_alternative": applied_alternative,
        "alternative_error": alternative_error,
        "empty_selection": empty_selection,
        "current_page": "route_planner",
    }

    if _is_async_request(request):
        if result and result["fits_limit"]:
            status = f"Маршрут рассчитан: {result['total_minutes']} минут."
        elif result:
            status = f"Лимит превышен на {result['over_limit_minutes']} минут."
        elif empty_selection:
            status = "Выберите хотя бы одну площадку."
        else:
            status = "Проверьте введённые значения."
        return _async_page_response(request, "route.html", context, status)
    return render(request, "route.html", context)


def taraz_map(request):
    requested_city_id = request.GET.get("city", "astana")
    requested_transport = request.GET.get("transport", "public_transport")
    route_requested = request.GET.get("show_route") == "1"
    city_error = None
    if requested_city_id not in CITY_PLACES:
        city_id = "astana"
        city_error = "Выберите город из списка."
    else:
        city_id = requested_city_id

    transport_error = None
    if requested_transport not in ROUTE_TRANSPORTS:
        transport = "public_transport"
        transport_error = "Выберите тип транспорта из списка."
    else:
        transport = requested_transport

    places_by_id = CITY_PLACES[city_id]
    default_start_id, default_destination_id = DEFAULT_ROUTE_ENDPOINTS[city_id]
    requested_start_id = request.GET.get("start", default_start_id)
    requested_destination_id = request.GET.get(
        "destination",
        default_destination_id,
    )
    route_error = city_error or transport_error

    start_is_valid = requested_start_id in places_by_id
    destination_is_valid = requested_destination_id in places_by_id
    start_id = requested_start_id if start_is_valid else default_start_id
    destination_id = (
        requested_destination_id
        if destination_is_valid
        else default_destination_id
    )

    if route_requested and route_error is None:
        if not start_is_valid or not destination_is_valid:
            route_error = "Выберите начальную и конечную точки из списка."
        elif start_id == destination_id:
            route_error = "Начальная и конечная точки должны различаться."

    api_key = os.environ.get("TWOGIS_API_KEY", "").strip()
    route_options = []

    if route_requested and route_error is None:
        if not api_key and os.environ.get("QADAM_STATIC_DEMO") == "1":
            route_error = (
                "В онлайн-демо построение маршрутов 2GIS отключено: ключ нельзя "
                "хранить в публичном коде. Карта и точки доступны; полный "
                "вариант запускается локально с TWOGIS_API_KEY."
            )
        elif not api_key:
            route_error = (
                "Для построения маршрута нужен demo-ключ 2GIS. Задайте его "
                "в переменной TWOGIS_API_KEY "
                "и перезапустите Django."
            )
        else:
            try:
                route_options = get_route_options(
                    places_by_id[start_id],
                    places_by_id[destination_id],
                    api_key,
                    transport,
                )
            except RouteCalculationError as error:
                route_error = str(error)
            else:
                if not route_options:
                    route_error = (
                        "2GIS не вернул варианты для этих точек и выбранного "
                        "типа транспорта. Проверьте покрытие в этом городе."
                    )

    context = {
        "cities": [
            {"id": city_id, "name": city_name}
            for city_id, city_name in CITY_NAMES.items()
        ],
        "city_id": city_id,
        "city_name": CITY_NAMES[city_id],
        "places": list(places_by_id.values()),
        "start_id": start_id,
        "destination_id": destination_id,
        "transport_options": [
            {"id": transport_id, "name": transport_name}
            for transport_id, transport_name in ROUTE_TRANSPORTS.items()
        ],
        "transport": transport,
        "transport_name": ROUTE_TRANSPORTS[transport],
        "route_options": route_options,
        "route_error": route_error,
        "api_key_configured": bool(api_key),
        "route_requested": route_requested,
        "current_page": "taraz_map",
    }

    if _is_async_request(request):
        if route_options:
            status = (
                f"Найдено вариантов ({ROUTE_TRANSPORTS[transport]}): "
                f"{len(route_options)}."
            )
        elif route_error:
            status = route_error
        else:
            status = f"Выбран город: {CITY_NAMES[city_id]}."
        response = _async_page_response(
            request,
            "taraz_map.html",
            context,
            status,
            places=context["places"],
            route_options=route_options,
            city_id=city_id,
            city_name=context["city_name"],
            transport=transport,
        )
        return response
    return render(request, "taraz_map.html", context)
