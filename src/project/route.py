from itertools import combinations


PLACE_VISIT_MINUTES = {
    "Зал домбры": 20,
    "Мастерская орнамента": 30,
    "Фотогалерея": 15,
    "Гончарная мастерская": 20,
    "Площадка народных игр": 15,
    "Чайная с баурсаками": 15,
}

MINUTES_PER_TRANSFER = 5


def calculate_route(selected_places: list[str], limit_minutes: int) -> dict:
    if not isinstance(limit_minutes, int) or isinstance(limit_minutes, bool) or limit_minutes <= 0:
        raise ValueError("Лимит должен быть целым числом больше нуля.")

    if len(selected_places) != len(set(selected_places)):
        raise ValueError("Каждую площадку можно выбрать только один раз.")

    for place in selected_places:
        if place not in PLACE_VISIT_MINUTES:
            raise ValueError(f"Неизвестная площадка: {place}")

    visit_minutes = sum(PLACE_VISIT_MINUTES[place] for place in selected_places)
    transfer_count = max(0, len(selected_places) - 1)
    transfer_minutes = transfer_count * MINUTES_PER_TRANSFER
    total_minutes = visit_minutes + transfer_minutes

    return {
        "selected_places": selected_places.copy(),
        "visit_minutes": visit_minutes,
        "transfer_count": transfer_count,
        "transfer_minutes": transfer_minutes,
        "total_minutes": total_minutes,
        "remaining_minutes": max(0, limit_minutes - total_minutes),
        "over_limit_minutes": max(0, total_minutes - limit_minutes),
        "fits_limit": total_minutes <= limit_minutes,
    }


def suggest_route_alternatives(
    selected_places: list[str],
    limit_minutes: int,
) -> list[dict]:
    route_before = calculate_route(selected_places, limit_minutes)
    if route_before["fits_limit"]:
        return []

    replacement_places = [
        place for place in PLACE_VISIT_MINUTES if place not in selected_places
    ]
    suggestions = []
    seen_routes = set()

    for remove_count in range(1, len(selected_places) + 1):
        for removed_places in combinations(selected_places, remove_count):
            retained_places = [
                place for place in selected_places if place not in removed_places
            ]
            candidates = [(retained_places, None)] if retained_places else []
            candidates.extend(
                (retained_places + [place], place)
                for place in replacement_places
            )

            for candidate_places, added_place in candidates:
                if not candidate_places:
                    continue
                route_after = calculate_route(candidate_places, limit_minutes)
                if not route_after["fits_limit"]:
                    continue

                route_key = tuple(candidate_places)
                if route_key in seen_routes:
                    continue
                seen_routes.add(route_key)
                suggestions.append(
                    {
                        "removed_places": list(removed_places),
                        "added_place": added_place,
                        "before": route_before,
                        "after": route_after,
                    }
                )

    suggestions.sort(
        key=lambda suggestion: (
            -len(suggestion["after"]["selected_places"]),
            suggestion["added_place"] is None,
            -suggestion["after"]["total_minutes"],
            len(suggestion["removed_places"]),
        )
    )
    return suggestions[:3]
