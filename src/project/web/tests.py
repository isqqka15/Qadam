import io
import json
import os
from urllib.error import HTTPError
from unittest.mock import patch

from django.test import SimpleTestCase

from project.route import suggest_best_removal
from project.web.taraz import (
    TARAZ_PLACES,
    TransitRouteError,
    get_public_transport_routes,
)


class RoutePageTests(SimpleTestCase):
    def test_get_shows_place_choices_and_time_limit(self):
        response = self.client.get("/walk/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Зал домбры — Музыка, 20 мин")
        self.assertContains(response, "Мастерская орнамента — Ремёсла, 30 мин")
        self.assertContains(response, "Фотогалерея — История, 15 мин")

    def test_post_displays_route_calculation(self):
        response = self.client.post(
            "/walk/",
            {
                "places": ["Зал домбры", "Мастерская орнамента"],
                "limit_minutes": "50",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Время визитов: 50 мин")
        self.assertContains(response, "Переходы: 5 мин")
        self.assertContains(response, "Итого: 55 мин")
        self.assertContains(response, "Превышение лимита: 5 мин.")

    def test_post_rejects_non_positive_time_limit(self):
        response = self.client.post(
            "/walk/",
            {"places": ["Зал домбры"], "limit_minutes": "0"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Введите число минут больше нуля.")

    def test_suggests_best_removal_without_changing_current_route(self):
        response = self.client.post(
            "/walk/",
            {
                "places": [
                    "Зал домбры",
                    "Мастерская орнамента",
                    "Фотогалерея",
                ],
                "limit_minutes": "50",
            },
        )

        self.assertEqual(response.context["result"]["total_minutes"], 75)
        self.assertEqual(
            response.context["suggestion"]["removed_place"],
            "Зал домбры",
        )
        self.assertEqual(
            response.context["suggestion"]["after"]["total_minutes"],
            50,
        )
        self.assertContains(response, "Принять предложение")

    def test_accepting_suggestion_updates_route_after_confirmation(self):
        response = self.client.post(
            "/walk/",
            {
                "places": [
                    "Зал домбры",
                    "Мастерская орнамента",
                    "Фотогалерея",
                ],
                "limit_minutes": "50",
                "action": "apply_suggestion",
            },
        )

        self.assertEqual(response.context["result"]["total_minutes"], 50)
        self.assertEqual(
            response.context["result"]["selected_places"],
            ["Мастерская орнамента", "Фотогалерея"],
        )
        self.assertContains(response, "Предложение принято")

    def test_no_removal_is_suggested_if_it_would_leave_no_stops(self):
        suggestion = suggest_best_removal(["Зал домбры"], 10)

        self.assertIsNone(suggestion)

    def test_page_explains_when_no_removal_fits_the_limit(self):
        response = self.client.post(
            "/walk/",
            {"places": ["Зал домбры"], "limit_minutes": "10"},
        )

        self.assertContains(
            response,
            "Не удалось убрать одну остановку так, чтобы уложиться в лимит.",
        )
        self.assertNotContains(response, "Принять предложение")


class HomePageTests(SimpleTestCase):
    def test_home_page_offers_both_sections(self):
        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Выбери свой маршрут")
        self.assertContains(response, 'href="/walk/"')
        self.assertContains(response, 'href="/taraz/"')
        self.assertContains(response, "Культурная прогулка")
        self.assertContains(response, "Как добраться в Таразе")


class TarazMapPageTests(SimpleTestCase):
    def test_map_page_shows_destinations_without_a_key(self):
        with patch.dict(os.environ, {"TWOGIS_API_KEY": ""}):
            response = self.client.get("/taraz/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "ТРЦ MART")
        self.assertContains(response, "Парк Қайрат Рысқұлбеков")
        self.assertContains(response, "Создать ключ")

    def test_map_page_confirms_key_is_configured_without_showing_it(self):
        with patch.dict(os.environ, {"TWOGIS_API_KEY": "test-secret"}):
            response = self.client.get("/taraz/")

        self.assertContains(response, "2GIS подключён · ключ хранится на сервере")
        self.assertNotContains(response, "test-secret")

    def test_route_request_explains_when_key_is_missing(self):
        with patch.dict(os.environ, {"TWOGIS_API_KEY": ""}):
            response = self.client.get(
                "/taraz/",
                {"start": "mart", "destination": "park", "show_route": "1"},
            )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "demo-ключ 2GIS")

    def test_route_request_uses_server_key_and_displays_approximate_result(self):
        options = [
            {
                "approximate_minutes": 15,
                "distance_km": 2.5,
                "transfer_count": 1,
                "crossing_count": 0,
                "segments": [
                    {
                        "label": "Остановка «Центральная»: автобус 7",
                        "kind": "transit",
                        "geometry": [[42.89, 71.37], [42.90, 71.38]],
                    }
                ],
            }
        ]
        with (
            patch.dict(os.environ, {"TWOGIS_API_KEY": "test-secret"}),
            patch(
                "project.web.views.get_public_transport_routes",
                return_value=options,
            ) as get_routes,
        ):
            response = self.client.get(
                "/taraz/",
                {"start": "mart", "destination": "park", "show_route": "1"},
            )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Примерно 15 мин")
        self.assertContains(response, "автобус 7")
        self.assertNotContains(response, "test-secret")
        get_routes.assert_called_once_with(
            TARAZ_PLACES["mart"],
            TARAZ_PLACES["park"],
            "test-secret",
        )

    def test_route_request_rejects_the_same_start_and_destination(self):
        response = self.client.get(
            "/taraz/",
            {"start": "park", "destination": "park", "show_route": "1"},
        )

        self.assertContains(response, "должны различаться")

    def test_2gis_response_is_simplified_for_the_map(self):
        api_response = [
            {
                "total_duration": 908,
                "total_distance": 2500,
                "transfer_count": 1,
                "crossing_count": 0,
                "movements": [
                    {
                        "type": "passage",
                        "waypoint": {"name": "Центральная", "subtype": "bus"},
                        "routes": [
                            {
                                "names": ["7"],
                                "subtype": "bus",
                                "subtype_name": "автобус",
                            }
                        ],
                        "alternatives": [
                            {
                                "geometry": [
                                    {
                                        "selection": (
                                            "LINESTRING(71.37 42.89, 71.38 42.90)"
                                        )
                                    }
                                ]
                            }
                        ],
                    }
                ],
            }
        ]
        response = io.BytesIO(json.dumps(api_response).encode("utf-8"))
        with patch("project.web.taraz.urlopen", return_value=response) as urlopen:
            routes = get_public_transport_routes(
                TARAZ_PLACES["mart"],
                TARAZ_PLACES["park"],
                "test-secret",
            )

        request = urlopen.call_args.args[0]
        request_data = json.loads(request.data.decode("utf-8"))
        self.assertIn("key=test-secret", request.full_url)
        self.assertEqual(
            request_data["source"]["point"],
            {"lat": 42.8999847, "lon": 71.38923},
        )
        self.assertEqual(request_data["target"]["point"], {"lat": 42.8987629, "lon": 71.3699142})
        self.assertFalse(request_data["with_schedule"])
        self.assertEqual(request_data["max_results"], 3)
        self.assertEqual(routes[0]["approximate_minutes"], 15)
        self.assertEqual(routes[0]["distance_km"], 2.5)
        self.assertEqual(
            routes[0]["segments"][0]["geometry"],
            [[42.89, 71.37], [42.90, 71.38]],
        )

    def test_2gis_http_error_is_reported_without_exposing_request_details(self):
        error = HTTPError(
            "https://routing.api.2gis.com/public_transport/2.0?key=test-secret",
            502,
            "Bad Gateway",
            None,
            None,
        )
        with patch("project.web.taraz.urlopen", side_effect=error):
            with self.assertRaises(TransitRouteError) as raised:
                get_public_transport_routes(
                    TARAZ_PLACES["mart"],
                    TARAZ_PLACES["park"],
                    "test-secret",
                )
        self.assertIn("HTTP 502", str(raised.exception))
        self.assertNotIn("test-secret", str(raised.exception))

    def test_2gis_route_options_are_limited_to_three(self):
        api_response = [
            {"total_duration": 600, "total_distance": 1000}
            for _ in range(5)
        ]
        response = io.BytesIO(json.dumps(api_response).encode("utf-8"))
        with patch("project.web.taraz.urlopen", return_value=response):
            routes = get_public_transport_routes(
                TARAZ_PLACES["mart"],
                TARAZ_PLACES["park"],
                "test-secret",
            )

        self.assertEqual(len(routes), 3)
