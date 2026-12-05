import json
from datetime import datetime, timedelta
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


TARAZ_PLACES = {
    "mart": {
        "id": "mart",
        "name": "ТРЦ MART",
        "lat": 42.8999847,
        "lon": 71.3892300,
    },
    "tekturmas": {
        "id": "tekturmas",
        "name": "Мавзолей Тектурмас",
        "lat": 42.8773161,
        "lon": 71.4181238,
    },
    "karakhan": {
        "id": "karakhan",
        "name": "Мавзолей Карахана",
        "lat": 42.8987383,
        "lon": 71.3850319,
    },
    "dautbek": {
        "id": "dautbek",
        "name": "Мавзолей Шамансура Даутбека",
        "lat": 42.899137,
        "lon": 71.386327,
    },
    "grand_bazar": {
        "id": "grand_bazar",
        "name": "ТЦ Grand Bazar",
        "lat": 42.898849,
        "lon": 71.40759,
    },
    "imiti": {
        "id": "imiti",
        "name": "ТЦ Имити",
        "lat": 42.892439,
        "lon": 71.348025,
    },
    "mart_magnat": {
        "id": "mart_magnat",
        "name": "ТЦ Mart Magnat",
        "lat": 42.894718,
        "lon": 71.359801,
    },
    "park": {
        "id": "park",
        "name": "Парк Қайрат Рысқұлбеков",
        "lat": 42.8987629,
        "lon": 71.3699142,
    },
    "zhenis": {
        "id": "zhenis",
        "name": "Парк «Жеңіс»",
        "lat": 42.89455,
        "lon": 71.356125,
    },
    "first_president_park": {
        "id": "first_president_park",
        "name": "Парк Первого Президента",
        "lat": 42.900653,
        "lon": 71.341265,
    },
}

ASTANA_PLACES = {
    "baiterek": {
        "id": "baiterek",
        "name": "Монумент «Бәйтерек»",
        "lat": 51.1282863,
        "lon": 71.4304556,
    },
    "khan_shatyr": {
        "id": "khan_shatyr",
        "name": "ТРЦ «Хан Шатыр»",
        "lat": 51.1325048,
        "lon": 71.4038607,
    },
    "national_museum": {
        "id": "national_museum",
        "name": "Национальный музей Республики Казахстан",
        "lat": 51.120219,
        "lon": 71.470355,
    },
    "palace_of_peace": {
        "id": "palace_of_peace",
        "name": "Дворец мира и согласия",
        "lat": 51.123123,
        "lon": 71.4634559,
    },
    "hazret_sultan": {
        "id": "hazret_sultan",
        "name": "Мечеть Хазрет Султан",
        "lat": 51.1254495,
        "lon": 71.4721422,
    },
    "abu_nasr_mosque": {
        "id": "abu_nasr_mosque",
        "name": "Мечеть Әбу Насыр әл-Фараби",
        "lat": 51.126665,
        "lon": 71.4155688,
    },
    "expo": {
        "id": "expo",
        "name": "ЭКСПО-2017 и павильон «Нур Әлем»",
        "lat": 51.0920974,
        "lon": 71.4146255,
    },
    "mega_silk_way": {
        "id": "mega_silk_way",
        "name": "ТРЦ Mega Silk Way",
        "lat": 51.0890861,
        "lon": 71.4072859,
    },
    "central_park": {
        "id": "central_park",
        "name": "Центральный парк",
        "lat": 51.1436,
        "lon": 71.4115,
    },
    "botanical_garden": {
        "id": "botanical_garden",
        "name": "Ботанический сад",
        "lat": 51.0917,
        "lon": 71.4297,
    },
}

CITY_PLACES = {
    "astana": ASTANA_PLACES,
    "taraz": TARAZ_PLACES,
}

CITY_NAMES = {
    "astana": "Астана",
    "taraz": "Тараз",
}

DEFAULT_ROUTE_ENDPOINTS = {
    "astana": ("baiterek", "khan_shatyr"),
    "taraz": ("mart", "park"),
}

ROUTING_URL = "https://routing.api.2gis.com/public_transport/2.0"
ROAD_ROUTING_URL = "https://routing.api.2gis.com/routing/7.0.0/global"

ROUTE_TRANSPORTS = {
    "public_transport": "Общественный транспорт",
    "driving": "Автомобиль",
    "walking": "Пешком",
}


class RouteCalculationError(Exception):
    pass


def _http_error_message(status):
    if status == 429:
        return (
            "2GIS временно ограничил количество запросов (HTTP 429). "
            "Возможно, исчерпан лимит ключа; подождите и попробуйте позже."
        )
    if status in {401, 403}:
        return (
            f"2GIS отклонил ключ или у него нет доступа к API (HTTP {status}). "
            "Проверьте права ключа в 2GIS."
        )
    if status >= 500:
        return f"Сервис 2GIS временно недоступен (HTTP {status}). Попробуйте позже."
    return f"2GIS вернул ошибку HTTP {status}. Проверьте параметры маршрута."


def _items(value):
    if isinstance(value, list):
        return value
    if isinstance(value, dict):
        return list(value.values())
    return []


def _names(value):
    if isinstance(value, str):
        return [value]
    return [str(item) for item in _items(value) if item]


def _line_points(selection):
    if not isinstance(selection, str) or not selection.startswith("LINESTRING("):
        return []

    points = []
    for pair in selection[len("LINESTRING(") : -1].split(","):
        coordinates = pair.split()
        if len(coordinates) != 2:
            continue
        try:
            lon, lat = (float(coordinate) for coordinate in coordinates)
        except ValueError:
            continue
        points.append([lat, lon])
    return points if len(points) > 1 else []


def _movement_geometry(movement):
    points = []
    alternatives = _items(movement.get("alternatives"))
    if alternatives:
        for geometry in _items(alternatives[0].get("geometry")):
            points.extend(_line_points(geometry.get("selection")))
    return points


def _transport_label(transport_type):
    return {
        "bus": "автобус",
        "trolleybus": "троллейбус",
        "tram": "трамвай",
        "shuttle_bus": "маршрутка",
        "metro": "метро",
    }.get(transport_type, "транспорт")


def _format_movement(movement):
    waypoint = movement.get("waypoint") or {}
    if movement.get("type") == "passage":
        route_labels = []
        for route in _items(movement.get("routes")):
            names = _names(route.get("names"))
            label = route.get("subtype_name") or _transport_label(
                route.get("subtype")
            )
            route_labels.extend(f"{label} {name}" for name in names)
        if not route_labels:
            route_labels.append(
                _transport_label(waypoint.get("subtype"))
            )
        stop_name = waypoint.get("name")
        label = ", ".join(route_labels)
        if stop_name:
            label = f"Остановка «{stop_name}»: {label}"
    else:
        label = "Пешком"

    return {
        "label": label,
        "kind": "transit" if movement.get("type") == "passage" else "walk",
        "geometry": _movement_geometry(movement),
    }


def _format_route(route):
    try:
        duration_seconds = int(route["total_duration"])
        distance_meters = int(route["total_distance"])
    except (KeyError, TypeError, ValueError):
        return None
    if duration_seconds < 0 or distance_meters < 0:
        return None

    approximate_minutes = max(5, ((duration_seconds + 150) // 300) * 5)
    segments = [
        _format_movement(movement)
        for movement in _items(route.get("movements"))
        if isinstance(movement, dict)
    ]
    return {
        "approximate_minutes": approximate_minutes,
        "distance_km": round(distance_meters / 1000, 1),
        "transfer_count": route.get("transfer_count", 0),
        "crossing_count": route.get("crossing_count", 0),
        "segments": segments,
    }


def _format_road_route(route, transport):
    try:
        duration_seconds = int(route["total_duration"])
        distance_meters = int(route["total_distance"])
    except (KeyError, TypeError, ValueError):
        return None
    if duration_seconds < 0 or distance_meters < 0:
        return None

    segments = []
    for label, field in (
        ("Начальный участок пешком", "begin_pedestrian_path"),
        (None, "maneuvers"),
        ("Конечный участок пешком", "end_pedestrian_path"),
    ):
        if field == "maneuvers":
            for maneuver in _items(route.get(field)):
                if not isinstance(maneuver, dict):
                    continue
                path = maneuver.get("outcoming_path") or {}
                geometry = []
                for part in _items(path.get("geometry")):
                    geometry.extend(_line_points(part.get("selection")))
                instruction = (
                    path.get("outcoming_path_comment")
                    or maneuver.get("comment")
                )
                if instruction or geometry:
                    segments.append(
                        {
                            "label": instruction or "Продолжайте маршрут",
                            "kind": "walk" if transport == "walking" else "driving",
                            "geometry": geometry,
                        }
                    )
            continue

        path = route.get(field) or {}
        geometry_data = path.get("geometry") or {}
        geometry = _line_points(geometry_data.get("selection"))
        if geometry:
            segments.append(
                {"label": label, "kind": "walk", "geometry": geometry}
            )

    return {
        "approximate_minutes": max(
            1,
            ((duration_seconds + 150) // 300) * 5,
        ),
        "distance_km": round(distance_meters / 1000, 1),
        "transfer_count": 0,
        "crossing_count": 0,
        "segments": segments,
    }


def get_public_transport_routes(start, destination, api_key):
    now = datetime.now().astimezone()
    departure = now.replace(
        hour=12,
        minute=0,
        second=0,
        microsecond=0,
    )
    if departure <= now:
        departure += timedelta(days=1)

    payload = {
        "source": {"point": {"lat": start["lat"], "lon": start["lon"]}},
        "target": {
            "point": {
                "lat": destination["lat"],
                "lon": destination["lon"],
            }
        },
        "transport": ["bus", "trolleybus", "tram", "shuttle_bus", "pedestrian"],
        "start_time": int(departure.timestamp()),
        "with_schedule": False,
        "max_results": 3,
        "locale": "ru",
    }
    request = Request(
        f"{ROUTING_URL}?{urlencode({'key': api_key})}",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Accept": "application/json",
            "Content-Type": "application/json",
        },
        method="POST",
    )

    response_status = None
    content_type = None
    try:
        with urlopen(request, timeout=10) as response:
            response_data = response.read()
            response_status = getattr(response, "status", None)
            headers = getattr(response, "headers", None)
            if headers is not None:
                content_type = headers.get("Content-Type")
    except HTTPError as error:
        raise RouteCalculationError(_http_error_message(error.code)) from None
    except (URLError, TimeoutError):
        raise RouteCalculationError(
            "Не удалось связаться с 2GIS. Проверьте подключение и попробуйте позже."
        ) from None

    if response_status == 204:
        return []

    try:
        routes_data = json.loads(response_data)
    except (json.JSONDecodeError, UnicodeDecodeError):
        response_details = []
        if response_status is not None:
            response_details.append(f"HTTP {response_status}")
        if content_type:
            response_details.append(content_type)
        details = f" ({', '.join(response_details)})" if response_details else ""
        raise RouteCalculationError(
            f"2GIS вернул ответ, который не удалось прочитать{details}."
        ) from None

    if isinstance(routes_data, dict) and "result" in routes_data:
        routes_data = routes_data["result"]
    if not isinstance(routes_data, (list, dict)):
        raise RouteCalculationError("2GIS вернул ответ в неожиданном формате.")

    return [
        formatted
        for route in _items(routes_data)
        if isinstance(route, dict)
        if (formatted := _format_route(route)) is not None
    ][:3]


def get_road_routes(start, destination, api_key, transport):
    if transport not in {"driving", "walking"}:
        raise RouteCalculationError("Выбран неизвестный тип транспорта.")

    point_type = "walking" if transport == "walking" else "stop"
    payload = {
        "points": [
            {"type": point_type, "lat": start["lat"], "lon": start["lon"]},
            {
                "type": point_type,
                "lat": destination["lat"],
                "lon": destination["lon"],
            },
        ],
        "transport": transport,
        "route_mode": "fastest",
        "output": "detailed",
        "locale": "ru",
    }
    if transport == "driving":
        payload["traffic_mode"] = "jam"

    request = Request(
        f"{ROAD_ROUTING_URL}?{urlencode({'key': api_key})}",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Accept": "application/json",
            "Content-Type": "application/json",
        },
        method="POST",
    )

    try:
        with urlopen(request, timeout=10) as response:
            response_data = response.read()
            response_status = getattr(response, "status", None)
            headers = getattr(response, "headers", None)
            content_type = headers.get("Content-Type") if headers else None
    except HTTPError as error:
        raise RouteCalculationError(_http_error_message(error.code)) from None
    except (URLError, TimeoutError):
        raise RouteCalculationError(
            "Не удалось связаться с 2GIS. Проверьте подключение и попробуйте позже."
        ) from None

    if response_status == 204:
        return []

    try:
        routes_data = json.loads(response_data)
    except (json.JSONDecodeError, UnicodeDecodeError):
        response_details = []
        if response_status is not None:
            response_details.append(f"HTTP {response_status}")
        if content_type:
            response_details.append(content_type)
        details = f" ({', '.join(response_details)})" if response_details else ""
        raise RouteCalculationError(
            f"2GIS вернул ответ, который не удалось прочитать{details}."
        ) from None

    if isinstance(routes_data, dict):
        if routes_data.get("type") == "error" or routes_data.get(
            "status"
        ) not in (None, "OK"):
            raise RouteCalculationError(
                "2GIS не смог построить маршрут для выбранных точек."
            )
        routes_data = routes_data.get("result", [])
    if not isinstance(routes_data, (list, dict)):
        raise RouteCalculationError("2GIS вернул ответ в неожиданном формате.")

    return [
        formatted
        for route in _items(routes_data)
        if isinstance(route, dict)
        if (formatted := _format_road_route(route, transport)) is not None
    ][:3]


def get_route_options(start, destination, api_key, transport):
    if transport == "public_transport":
        return get_public_transport_routes(start, destination, api_key)
    return get_road_routes(start, destination, api_key, transport)
