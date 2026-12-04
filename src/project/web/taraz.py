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
    "aisha_bibi": {
        "id": "aisha_bibi",
        "name": "Мавзолей Айша-Биби",
        "lat": 42.8337914,
        "lon": 71.2104698,
    },
    "park": {
        "id": "park",
        "name": "Парк Қайрат Рысқұлбеков",
        "lat": 42.8987629,
        "lon": 71.3699142,
    },
}

ROUTING_URL = "https://routing.api.2gis.com/public_transport/2.0"


class TransitRouteError(Exception):
    pass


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

    try:
        with urlopen(request, timeout=10) as response:
            response_data = response.read()
    except HTTPError as error:
        raise TransitRouteError(
            f"2GIS вернул ошибку HTTP {error.code}. Проверьте demo-ключ."
        ) from None
    except (URLError, TimeoutError):
        raise TransitRouteError(
            "Не удалось связаться с 2GIS. Проверьте подключение и попробуйте позже."
        ) from None

    try:
        routes_data = json.loads(response_data)
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise TransitRouteError(
            "2GIS вернул ответ, который не удалось прочитать."
        ) from None

    if isinstance(routes_data, dict) and "result" in routes_data:
        routes_data = routes_data["result"]
    if not isinstance(routes_data, (list, dict)):
        raise TransitRouteError("2GIS вернул ответ в неожиданном формате.")

    return [
        formatted
        for route in _items(routes_data)
        if isinstance(route, dict)
        if (formatted := _format_route(route)) is not None
    ][:3]
