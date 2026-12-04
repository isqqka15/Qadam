from django.test import SimpleTestCase

from project.route import suggest_best_removal


class RoutePageTests(SimpleTestCase):
    def test_get_shows_place_choices_and_time_limit(self):
        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Зал домбры — Музыка, 20 мин")
        self.assertContains(response, "Мастерская орнамента — Ремёсла, 30 мин")
        self.assertContains(response, "Фотогалерея — История, 15 мин")

    def test_post_displays_route_calculation(self):
        response = self.client.post(
            "/",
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
            "/",
            {"places": ["Зал домбры"], "limit_minutes": "0"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Введите число минут больше нуля.")

    def test_suggests_best_removal_without_changing_current_route(self):
        response = self.client.post(
            "/",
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
            "/",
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
            "/",
            {"places": ["Зал домбры"], "limit_minutes": "10"},
        )

        self.assertContains(
            response,
            "Не удалось убрать одну остановку так, чтобы уложиться в лимит.",
        )
        self.assertNotContains(response, "Принять предложение")
