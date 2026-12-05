const places = [
  { id: "dombra", name: "Зал домбры", theme: "Музыка", minutes: 20, number: "01" },
  { id: "ornament", name: "Мастерская орнамента", theme: "Ремёсла", minutes: 30, number: "02" },
  { id: "gallery", name: "Фотогалерея", theme: "История", minutes: 15, number: "03" },
];

const TRANSIT_MINUTES = 5;
const selectedPlaceIds = new Set(places.map((place) => place.id));
const placeList = document.querySelector("#place-list");
const selectionCount = document.querySelector("#selection-count");
const timeLimitInput = document.querySelector("#time-limit");
const limitError = document.querySelector("#limit-error");
const routeContent = document.querySelector("#route-content");

function createElement(tag, className, text) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text !== undefined) element.textContent = text;
  return element;
}

function renderPlaces() {
  placeList.replaceChildren();

  places.forEach((place) => {
    const label = createElement("label", "place-card");
    const checkbox = document.createElement("input");
    checkbox.type = "checkbox";
    checkbox.value = place.id;
    checkbox.checked = selectedPlaceIds.has(place.id);
    checkbox.setAttribute("aria-label", `${place.name}, ${place.minutes} минут`);
    checkbox.addEventListener("change", () => {
      if (checkbox.checked) {
        selectedPlaceIds.add(place.id);
      } else {
        selectedPlaceIds.delete(place.id);
      }
      render();
    });

    const number = createElement("span", "place-number", place.number);
    const details = createElement("span", "place-details");
    details.append(
      createElement("span", "place-name", place.name),
      createElement("span", "place-theme", place.theme),
    );
    const duration = createElement("span", "place-duration");
    duration.append(
      createElement("strong", "", String(place.minutes)),
      createElement("span", "", "мин"),
    );
    label.append(checkbox, number, details, duration);
    placeList.append(label);
  });
}

function getSelectedPlaces() {
  return places.filter((place) => selectedPlaceIds.has(place.id));
}

function getRouteTime(route) {
  const visitMinutes = route.reduce((total, place) => total + place.minutes, 0);
  const transferMinutes = Math.max(0, route.length - 1) * TRANSIT_MINUTES;
  return { visitMinutes, transferMinutes, totalMinutes: visitMinutes + transferMinutes };
}

function findBestRemoval(route, timeLimit) {
  return route
    .map((placeToRemove) => {
      const remainingPlaces = route.filter((place) => place.id !== placeToRemove.id);
      return {
        placeToRemove,
        remainingPlaces,
        ...getRouteTime(remainingPlaces),
      };
    })
    .filter((option) => option.remainingPlaces.length > 0 && option.totalMinutes <= timeLimit)
    .reduce((best, option) => {
      if (best === null || option.totalMinutes > best.totalMinutes) return option;
      return best;
    }, null);
}

function renderEmptyRoute() {
  const empty = createElement("div", "empty-state");
  empty.append(
    createElement("span", "empty-icon", "＋"),
    createElement("h3", "", "Маршрут пока пуст"),
    createElement("p", "", "Добавьте хотя бы одну площадку, чтобы рассчитать прогулку."),
  );
  routeContent.replaceChildren(empty);
}

function renderRoute(route, timeLimit) {
  const { visitMinutes, transferMinutes, totalMinutes } = getRouteTime(route);
  const isOverLimit = totalMinutes > timeLimit;
  const routeBody = createElement("div", "route-body");
  const routeList = createElement("ol", "route-list");

  route.forEach((place, index) => {
    const item = createElement("li", "route-stop");
    const marker = createElement("span", "stop-marker", String(index + 1).padStart(2, "0"));
    const text = createElement("span", "stop-details");
    text.append(
      createElement("strong", "", place.name),
      createElement("span", "", `${place.theme} · ${place.minutes} мин`),
    );
    item.append(marker, text);
    routeList.append(item);

    if (index < route.length - 1) {
      const transfer = createElement("li", "transfer");
      transfer.setAttribute("aria-label", `Переход: ${TRANSIT_MINUTES} минут`);
      transfer.append(
        createElement("span", "transfer-line"),
        createElement("span", "transfer-label", `ПЕРЕХОД · ${TRANSIT_MINUTES} МИН`),
      );
      routeList.append(transfer);
    }
  });

  const breakdown = createElement("div", "time-breakdown");
  breakdown.append(
    createElement("span", "", "Время визитов"),
    createElement("strong", "", `${visitMinutes} мин`),
    createElement("span", "", "Переходы"),
    createElement("strong", "", `${transferMinutes} мин`),
  );

  const total = createElement("div", `route-total${isOverLimit ? " is-over" : ""}`);
  const totalText = createElement("div", "total-copy");
  totalText.append(
    createElement("span", "", "ИТОГО В ПУТИ"),
    createElement("strong", "", `${totalMinutes} мин`),
  );
  const difference = isOverLimit
    ? `На ${totalMinutes - timeLimit} мин больше лимита`
    : totalMinutes === timeLimit
      ? "Вы успеваете точно к отъезду"
      : `В запасе ${timeLimit - totalMinutes} мин`;
  total.append(totalText, createElement("span", "time-difference", difference));

  routeBody.append(routeList, breakdown, total);
  routeContent.replaceChildren(routeBody);

  if (!isOverLimit) {
    const status = createElement("p", "success-note");
    status.append(createElement("span", "success-icon", "✓"), "Отличный план — вы успеваете!");
    routeContent.append(status);
    return;
  }

  const bestOption = findBestRemoval(route, timeLimit);
  const recommendation = createElement("section", "recommendation");
  recommendation.setAttribute("aria-labelledby", "recommendation-title");
  const recommendationTitle = createElement(
    "h3",
    "",
    bestOption
      ? "Можно успеть, убрав одну остановку"
      : "Пока нет подходящего варианта",
  );
  recommendationTitle.id = "recommendation-title";
  recommendation.append(
    createElement("p", "recommendation-label", "ИДЕЯ ДЛЯ МАРШРУТА"),
    recommendationTitle,
  );

  if (bestOption) {
    const suggestion = createElement(
      "p",
      "recommendation-copy",
      `Если убрать «${bestOption.placeToRemove.name}», прогулка займёт ${bestOption.totalMinutes} мин.`,
    );
    const applyButton = createElement(
      "button",
      "suggestion-button",
      `Убрать «${bestOption.placeToRemove.name}»`,
    );
    applyButton.type = "button";
    applyButton.addEventListener("click", () => {
      selectedPlaceIds.delete(bestOption.placeToRemove.id);
      render();
    });
    recommendation.append(suggestion, applyButton);
  } else {
    recommendation.append(
      createElement(
        "p",
        "recommendation-copy",
        "Даже после удаления одной площадки маршрут не уложится в лимит. Измените выбор или увеличьте время.",
      ),
    );
  }

  routeContent.append(recommendation);
}

function render() {
  const route = getSelectedPlaces();
  const timeLimit = timeLimitInput.valueAsNumber;
  const isValidLimit = Number.isInteger(timeLimit) && timeLimit > 0;

  placeList.querySelectorAll('input[type="checkbox"]').forEach((checkbox) => {
    checkbox.checked = selectedPlaceIds.has(checkbox.value);
  });
  selectionCount.textContent = `${route.length} / ${places.length} выбрано`;
  limitError.hidden = isValidLimit;
  timeLimitInput.setAttribute("aria-invalid", String(!isValidLimit));

  if (!isValidLimit) {
    limitError.textContent = "Введите целое число минут больше нуля.";
    if (route.length === 0) {
      renderEmptyRoute();
    } else {
      routeContent.replaceChildren(
        createElement("p", "validation-state", "Укажите корректный лимит, чтобы рассчитать маршрут."),
      );
    }
    return;
  }

  if (route.length === 0) {
    renderEmptyRoute();
    return;
  }

  renderRoute(route, timeLimit);
}

timeLimitInput.addEventListener("input", render);

renderPlaces();
render();
