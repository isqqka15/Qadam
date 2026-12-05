import io
import json
import os
from urllib.error import HTTPError
from unittest.mock import patch

from django.test import SimpleTestCase

from project.route import suggest_route_alternatives
from project.web.taraz import (
    ASTANA_PLACES,
    TARAZ_PLACES,
    RouteCalculationError,
    get_road_routes,
    get_public_transport_routes,
)


class RoutePageTests(SimpleTestCase):
    def test_get_shows_place_choices_and_time_limit(self):
        response = self.client.get("/walk/")

        self.assertEqual(response.status_code, 200)
        for place, theme, minutes in [
            ("Зал домбры", "Музыка", 20),
            ("Мастерская орнамента", "Ремёсла", 30),
            ("Фотогалерея", "История", 15),
            ("Гончарная мастерская", "Ремёсла", 20),
            ("Площадка народных игр", "Традиции", 15),
            ("Чайная с баурсаками", "Гастрономия", 15),
        ]:
            self.assertContains(response, place)
            self.assertContains(response, theme)
            self.assertContains(response, f"{minutes} мин")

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

    def test_post_rejects_duplicate_place_values(self):
        response = self.client.post(
            "/walk/",
            {
                "places": ["Зал домбры", "Зал домбры"],
                "limit_minutes": "50",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Каждую площадку можно выбрать только один раз.")

    def test_suggests_multiple_replacements_without_changing_current_route(self):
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
        alternatives = response.context["alternatives"]
        self.assertGreaterEqual(len(alternatives), 2)
        self.assertTrue(all(item["after"]["fits_limit"] for item in alternatives))
        self.assertTrue(any(item["added_place"] for item in alternatives))
        self.assertContains(response, "Выбери, что заменить")
        self.assertContains(response, "Выбрать этот вариант")

    def test_accepting_an_alternative_updates_route_after_confirmation(self):
        selected_places = [
            "Зал домбры",
            "Мастерская орнамента",
            "Фотогалерея",
        ]
        alternatives = suggest_route_alternatives(selected_places, 50)
        chosen = alternatives[0]
        response = self.client.post(
            "/walk/",
            {
                "places": selected_places,
                "limit_minutes": "50",
                "action": "apply_alternative",
                "alternative_index": "0",
            },
        )

        self.assertEqual(
            response.context["result"]["total_minutes"],
            chosen["after"]["total_minutes"],
        )
        self.assertEqual(
            response.context["result"]["selected_places"],
            chosen["after"]["selected_places"],
        )
        self.assertContains(response, "Предложение принято")

    def test_invalid_alternative_index_does_not_change_the_route(self):
        response = self.client.post(
            "/walk/",
            {
                "places": [
                    "Зал домбры",
                    "Мастерская орнамента",
                    "Фотогалерея",
                ],
                "limit_minutes": "50",
                "action": "apply_alternative",
                "alternative_index": "999",
            },
        )

        self.assertEqual(response.context["result"]["total_minutes"], 75)
        self.assertIsNone(response.context["applied_alternative"])
        self.assertContains(response, "Этот вариант уже недоступен.")

    def test_no_alternative_is_returned_when_no_stop_can_fit(self):
        alternatives = suggest_route_alternatives(["Зал домбры"], 10)

        self.assertEqual(alternatives, [])

    def test_page_explains_when_no_alternative_fits_the_limit(self):
        response = self.client.post(
            "/walk/",
            {"places": ["Зал домбры"], "limit_minutes": "10"},
        )

        self.assertContains(
            response,
            "Не удалось подобрать вариант, который укладывается в лимит.",
        )
        self.assertNotContains(
            response,
            '<button type="submit">Выбрать этот вариант</button>',
        )

    def test_async_post_returns_updated_route_without_navigation(self):
        response = self.client.post(
            "/walk/",
            {
                "places": ["Зал домбры", "Мастерская орнамента"],
                "limit_minutes": "50",
            },
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )

        payload = json.loads(response.content)
        self.assertEqual(response.status_code, 200)
        self.assertIn("Итого: 55 мин", payload["html"])
        self.assertIn("Лимит превышен на 5 минут.", payload["status"])


class HomePageTests(SimpleTestCase):
    def test_home_page_offers_both_sections(self):
        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Культурная прогулка")
        self.assertContains(response, 'href="/walk/"')
        self.assertContains(response, 'href="/taraz/"')
        self.assertContains(response, "Схема ярмарки")
        self.assertContains(response, "Навигатор по Астане и Таразу")

    def test_accessibility_controls_and_skip_link_are_available(self):
        response = self.client.get("/")

        self.assertContains(response, 'href="#main-content"')
        self.assertContains(response, 'id="main-content" tabindex="-1"')
        self.assertContains(response, 'aria-label="Версия для слабовидящих"')
        self.assertContains(response, "Версия для слабовидящих")
        self.assertContains(response, 'id="speech-toggle"')
        self.assertContains(response, 'id="language-select"')
        self.assertContains(response, '<option value="kk">Қазақша</option>')
        self.assertContains(response, '<option value="en">English</option>')


class TarazMapPageTests(SimpleTestCase):
    def test_map_uses_the_openstreetmap_de_tiles_and_visible_attribution(self):
        response = self.client.get("/taraz/")

        self.assertContains(
            response,
            "https://tile.openstreetmap.de/{z}/{x}/{y}.png",
        )
        self.assertContains(response, "OpenStreetMap.de")
        self.assertContains(
            response,
            "https://www.openstreetmap.org/copyright",
        )

    def test_map_page_shows_destinations_without_a_key(self):
        with patch.dict(os.environ, {"TWOGIS_API_KEY": ""}):
            response = self.client.get("/taraz/", {"city": "taraz"})

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "ТРЦ MART")
        self.assertContains(response, "ТЦ Grand Bazar")
        self.assertContains(response, "ТЦ Имити")
        self.assertContains(response, "Парк Қайрат Рысқұлбеков")
        self.assertContains(response, "Парк «Жеңіс»")
        self.assertNotContains(response, "Мавзолей Айша-Биби")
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
                {
                    "city": "taraz",
                    "start": "mart",
                    "destination": "park",
                    "show_route": "1",
                },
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
                "project.web.views.get_route_options",
                return_value=options,
            ) as get_routes,
        ):
            response = self.client.get(
                "/taraz/",
                {
                    "city": "taraz",
                    "start": "mart",
                    "destination": "park",
                    "show_route": "1",
                },
            )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Примерно 15 мин")
        self.assertContains(response, "автобус 7")
        self.assertNotContains(response, "test-secret")
        get_routes.assert_called_once_with(
            TARAZ_PLACES["mart"],
            TARAZ_PLACES["park"],
            "test-secret",
            "public_transport",
        )

    def test_route_request_rejects_the_same_start_and_destination(self):
        response = self.client.get(
            "/taraz/",
            {
                "city": "taraz",
                "start": "park",
                "destination": "park",
                "show_route": "1",
            },
        )

        self.assertContains(response, "должны различаться")

    def test_transport_selector_offers_car_walking_and_public_transport(self):
        response = self.client.get("/taraz/")

        self.assertEqual(response.context["transport"], "public_transport")
        for transport_name in (
            "Общественный транспорт",
            "Автомобиль",
            "Пешком",
        ):
            self.assertContains(response, transport_name)

    def test_invalid_transport_is_rejected_without_calling_2gis(self):
        with (
            patch.dict(os.environ, {"TWOGIS_API_KEY": "test-secret"}),
            patch("project.web.views.get_route_options") as get_routes,
        ):
            response = self.client.get(
                "/taraz/",
                {
                    "transport": "hovercraft",
                    "show_route": "1",
                },
            )

        self.assertContains(response, "Выберите тип транспорта из списка.")
        self.assertEqual(response.context["transport"], "public_transport")
        get_routes.assert_not_called()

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

    def test_2gis_road_routing_supports_driving_and_walking(self):
        api_response = {
            "type": "result",
            "status": "OK",
            "result": [
                {
                    "total_duration": 725,
                    "total_distance": 3200,
                    "begin_pedestrian_path": {
                        "geometry": {
                            "selection": "LINESTRING(71.37 42.89, 71.371 42.891)"
                        }
                    },
                    "maneuvers": [
                        {
                            "outcoming_path_comment": "1 км прямо",
                            "outcoming_path": {
                                "geometry": [
                                    {
                                        "selection": (
                                            "LINESTRING(71.371 42.891, "
                                            "71.38 42.9)"
                                        )
                                    }
                                ]
                            },
                        }
                    ],
                    "end_pedestrian_path": {
                        "geometry": {
                            "selection": "LINESTRING(71.38 42.9, 71.381 42.901)"
                        }
                    },
                }
            ],
        }

        for transport in ("driving", "walking"):
            response = io.BytesIO(json.dumps(api_response).encode("utf-8"))
            with patch("project.web.taraz.urlopen", return_value=response) as urlopen:
                routes = get_road_routes(
                    TARAZ_PLACES["mart"],
                    TARAZ_PLACES["park"],
                    "test-secret",
                    transport,
                )

            request = urlopen.call_args.args[0]
            request_data = json.loads(request.data.decode("utf-8"))
            self.assertIn("/routing/7.0.0/global?key=test-secret", request.full_url)
            self.assertEqual(request_data["transport"], transport)
            self.assertEqual(
                request_data["points"],
                [
                    {
                        "type": "walking" if transport == "walking" else "stop",
                        "lat": 42.8999847,
                        "lon": 71.38923,
                    },
                    {
                        "type": "walking" if transport == "walking" else "stop",
                        "lat": 42.8987629,
                        "lon": 71.3699142,
                    },
                ],
            )
            self.assertEqual(request_data["output"], "detailed")
            self.assertEqual(routes[0]["approximate_minutes"], 10)
            self.assertEqual(routes[0]["distance_km"], 3.2)
            self.assertEqual(len(routes[0]["segments"]), 3)
            self.assertEqual(
                routes[0]["segments"][1]["geometry"],
                [[42.891, 71.371], [42.9, 71.38]],
            )
            if transport == "driving":
                self.assertEqual(request_data["traffic_mode"], "jam")
                self.assertEqual(routes[0]["segments"][1]["kind"], "driving")
            else:
                self.assertNotIn("traffic_mode", request_data)
                self.assertEqual(routes[0]["segments"][1]["kind"], "walk")

    def test_2gis_road_routing_reports_no_route_safely(self):
        api_response = {
            "type": "error",
            "status": "ROUTE_NOT_FOUND",
            "message": "sensitive provider details",
        }
        response = io.BytesIO(json.dumps(api_response).encode("utf-8"))
        with patch("project.web.taraz.urlopen", return_value=response):
            with self.assertRaises(RouteCalculationError) as raised:
                get_road_routes(
                    TARAZ_PLACES["mart"],
                    TARAZ_PLACES["park"],
                    "test-secret",
                    "driving",
                )

        self.assertIn("не смог построить маршрут", str(raised.exception))
        self.assertNotIn("sensitive provider details", str(raised.exception))
        self.assertNotIn("test-secret", str(raised.exception))

    def test_2gis_http_error_is_reported_without_exposing_request_details(self):
        error = HTTPError(
            "https://routing.api.2gis.com/public_transport/2.0?key=test-secret",
            502,
            "Bad Gateway",
            None,
            None,
        )
        with patch("project.web.taraz.urlopen", side_effect=error):
            with self.assertRaises(RouteCalculationError) as raised:
                get_public_transport_routes(
                    TARAZ_PLACES["mart"],
                    TARAZ_PLACES["park"],
                    "test-secret",
                )
        self.assertIn("HTTP 502", str(raised.exception))
        self.assertNotIn("test-secret", str(raised.exception))

    def test_2gis_rate_limit_is_explained_for_both_route_apis(self):
        error = HTTPError(
            "https://routing.api.2gis.com/?key=test-secret",
            429,
            "Too Many Requests",
            None,
            None,
        )
        route_calls = (
            (
                get_public_transport_routes,
                (TARAZ_PLACES["mart"], TARAZ_PLACES["park"], "test-secret"),
            ),
            (
                get_road_routes,
                (
                    TARAZ_PLACES["mart"],
                    TARAZ_PLACES["park"],
                    "test-secret",
                    "driving",
                ),
            ),
        )

        for route_function, arguments in route_calls:
            with self.subTest(route_function=route_function.__name__):
                with patch("project.web.taraz.urlopen", side_effect=error):
                    with self.assertRaises(RouteCalculationError) as raised:
                        route_function(*arguments)

                message = str(raised.exception)
                self.assertIn("HTTP 429", message)
                self.assertIn("лимит", message)
                self.assertNotIn("Проверьте demo-ключ", message)
                self.assertNotIn("test-secret", message)

    def test_2gis_non_json_response_reports_safe_metadata(self):
        class HtmlResponse(io.BytesIO):
            status = 200
            headers = {"Content-Type": "text/html; charset=utf-8"}

        with patch(
            "project.web.taraz.urlopen",
            return_value=HtmlResponse(b"<html>Service unavailable</html>"),
        ):
            with self.assertRaises(RouteCalculationError) as raised:
                get_public_transport_routes(
                    TARAZ_PLACES["mart"],
                    TARAZ_PLACES["grand_bazar"],
                    "test-secret",
                )

        self.assertIn("HTTP 200", str(raised.exception))
        self.assertIn("text/html", str(raised.exception))
        self.assertNotIn("Service unavailable", str(raised.exception))

    def test_2gis_no_content_response_means_no_routes(self):
        class NoContentResponse(io.BytesIO):
            status = 204
            headers = {"Content-Type": "application/json; charset=utf-8"}

        with patch(
            "project.web.taraz.urlopen",
            return_value=NoContentResponse(b""),
        ):
            routes = get_public_transport_routes(
                TARAZ_PLACES["mart"],
                TARAZ_PLACES["grand_bazar"],
                "test-secret",
            )

        self.assertEqual(routes, [])

    def test_map_page_explains_when_2gis_returns_no_routes(self):
        with (
            patch.dict(os.environ, {"TWOGIS_API_KEY": "test-secret"}),
            patch(
                "project.web.views.get_route_options",
                return_value=[],
            ),
        ):
            response = self.client.get(
                "/taraz/",
                {
                    "city": "taraz",
                    "start": "mart",
                    "destination": "grand_bazar",
                    "show_route": "1",
                },
            )

        self.assertContains(response, "2GIS не вернул варианты для этих точек")

    def test_map_page_explains_2gis_rate_limit_without_blame_for_the_key(self):
        error = HTTPError(
            "https://routing.api.2gis.com/?key=test-secret",
            429,
            "Too Many Requests",
            None,
            None,
        )
        with (
            patch.dict(os.environ, {"TWOGIS_API_KEY": "test-secret"}),
            patch("project.web.taraz.urlopen", side_effect=error),
        ):
            response = self.client.get(
                "/taraz/",
                {
                    "city": "taraz",
                    "start": "mart",
                    "destination": "park",
                    "show_route": "1",
                },
            )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "2GIS временно ограничил количество запросов")
        self.assertContains(response, "HTTP 429")
        self.assertNotContains(response, "Проверьте demo-ключ")
        self.assertNotContains(response, "test-secret")

    def test_city_navigation_defaults_to_astana_with_ten_destinations(self):
        response = self.client.get("/taraz/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["city_id"], "astana")
        self.assertEqual(len(response.context["places"]), 10)
        self.assertContains(response, "Монумент «Бәйтерек»")
        self.assertContains(response, "ТРЦ «Хан Шатыр»")
        self.assertContains(response, "ЭКСПО-2017 и павильон «Нур Әлем»")

    def test_city_navigation_can_switch_to_existing_taraz_destinations(self):
        response = self.client.get("/taraz/", {"city": "taraz"})

        self.assertEqual(response.context["city_id"], "taraz")
        self.assertEqual(len(response.context["places"]), 10)
        self.assertContains(response, "ТРЦ MART")

    def test_astana_route_uses_astana_places_with_the_server_key(self):
        options = [
            {
                "approximate_minutes": 20,
                "distance_km": 3.1,
                "transfer_count": 0,
                "crossing_count": 0,
                "segments": [],
            }
        ]
        with (
            patch.dict(os.environ, {"TWOGIS_API_KEY": "test-secret"}),
            patch(
                "project.web.views.get_route_options",
                return_value=options,
            ) as get_routes,
        ):
            response = self.client.get(
                "/taraz/",
                {
                    "city": "astana",
                    "start": "baiterek",
                    "destination": "khan_shatyr",
                    "transport": "driving",
                    "show_route": "1",
                },
                HTTP_X_REQUESTED_WITH="XMLHttpRequest",
            )

        payload = json.loads(response.content)
        self.assertEqual(response.status_code, 200)
        self.assertIn("Примерно 20 мин", payload["html"])
        self.assertEqual(payload["city_id"], "astana")
        self.assertEqual(payload["transport"], "driving")
        self.assertEqual(len(payload["route_options"]), 1)
        self.assertNotIn("test-secret", json.dumps(payload))
        get_routes.assert_called_once_with(
            ASTANA_PLACES["baiterek"],
            ASTANA_PLACES["khan_shatyr"],
            "test-secret",
            "driving",
        )

    def test_async_city_change_returns_city_places_and_html(self):
        response = self.client.get(
            "/taraz/",
            {"city": "taraz", "transport": "walking"},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )

        payload = json.loads(response.content)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(payload["city_id"], "taraz")
        self.assertEqual(payload["transport"], "walking")
        self.assertEqual(len(payload["places"]), 10)
        self.assertIn("ТРЦ MART", payload["html"])
        self.assertIn('value="walking" selected', payload["html"])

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
