PLACE_VISIT_MINUTES = {
    "Зал домбры": 20,
    "Мастерская орнамента": 30,
    "Фотогалерея": 15,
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


def suggest_best_removal(
    selected_places: list[str],
    limit_minutes: int,
) -> dict | None:
    route_before = calculate_route(selected_places, limit_minutes)
    if route_before["fits_limit"]:
        return None

    best_suggestion = None
    for place_to_remove in selected_places:
        remaining_places = [
            place for place in selected_places if place != place_to_remove
        ]
        if not remaining_places:
            continue

        route_after = calculate_route(remaining_places, limit_minutes)
        if not route_after["fits_limit"]:
            continue

        if (
            best_suggestion is None
            or route_after["total_minutes"]
            > best_suggestion["after"]["total_minutes"]
        ):
            best_suggestion = {
                "removed_place": place_to_remove,
                "before": route_before,
                "after": route_after,
            }

    return best_suggestion
