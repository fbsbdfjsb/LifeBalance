from datetime import timedelta
from math import isfinite, sqrt
from statistics import mean

from .catalog import PRESETS, PRODUCTS

GOALS = {"steps": 8000, "food": 0, "sleep": 480, "training": 3}
METRICS = {"steps": ("Шаги", "шагов"),
           "sleep": ("Сон", "мин"), "training": ("Тренировки", "мин"),
           "energy": ("Энергия", "из 10"), "mood": ("Самочувствие", "из 10"),
           "food": ("Питание", "ккал"), "water": ("Вода", "мл")}
MEALS = ("Завтрак", "Обед", "Ужин", "Перекус")


def sleep_minutes(start, end):
    if not all(isinstance(value, int) and 0 <= value < 1440 for value in (start, end)):
        raise ValueError("Укажите корректное время.")
    minutes = (end - start) % 1440
    if not minutes:
        raise ValueError("Время засыпания и пробуждения должно различаться.")
    return minutes


def validate_nutrition(values):
    if len(values) != 4 or any(not isfinite(value) or not 0 <= value <= limit
                               for value, limit in zip(values, (900, 100, 100, 100))):
        raise ValueError("На 100 г допустимо от 0 до 900 ккал и от 0 до 100 г каждого макронутриента.")
    if sum(values[1:]) > 100.001:
        raise ValueError("Сумма белков, жиров и углеводов не может превышать 100 г на 100 г продукта.")


def nutrition(items, catalog=None):
    catalog = FOODS if catalog is None else catalog
    totals = [0.0] * 4
    for name, grams, *saved_values in items:
        values = saved_values[0] if saved_values else catalog.get(name)
        if values is None or not isfinite(grams) or not 0 < grams <= 10000:
            raise ValueError("Выберите продукт или блюдо и укажите массу от 1 до 10 000 г.")
        for index, value in enumerate(values):
            totals[index] += value * grams / 100
    return tuple(totals)


FOODS = PRODUCTS | {
    name: tuple(value * 100 / sum(grams for _, grams in ingredients)
                for value in nutrition(ingredients, PRODUCTS))
    for name, (_, ingredients) in PRESETS.items()
}


def aggregate(entries):
    result = {}
    for kind, payload in entries:
        if kind == "food":
            values = nutrition(payload["items"])
            result["macros"] = tuple(a + b for a, b in zip(result.get("macros", (0,)*4), values))
            result["food"] = result["macros"][0]
        elif kind in ("sleep", "steps", "energy", "mood"):
            result[kind] = payload["value"]
        else:
            result[kind] = result.get(kind, 0) + payload["value"]
    return result


def plan(day, settings):
    tasks = [("walk", "Прогулка", settings["walk_time"]),
             ("sleep", "Подготовка ко сну", settings["sleep_time"])]
    if day.weekday() in settings["weekdays"]:
        tasks.append(("training", "Тренировка", settings["training_time"]))
    return sorted(tasks, key=lambda task: task[2])


def period_ranges(end, days):
    start = end - timedelta(days=days - 1)
    return (start, end), (start - timedelta(days=days), start - timedelta(days=1))


def goal_progress(series, goals):
    checks = [data[key] >= goals[key] for data in series.values()
              for key in ("sleep", "steps") if key in data]
    return (100 * mean(checks) if checks else None), len(checks)


def observations(series):
    messages = []
    pairs = [(d["sleep"], d["energy"]) for d in series.values() if "sleep" in d and "energy" in d]
    if len(pairs) >= 10:
        x, y = zip(*pairs)
        average_x, average_y = mean(x), mean(y)
        dx, dy = [i - average_x for i in x], [i - average_y for i in y]
        denominator = sqrt(sum(i*i for i in dx) * sum(i*i for i in dy))
        if denominator:
            r = sum(a*b for a, b in zip(dx, dy)) / denominator
            if abs(r) >= .5:
                direction = "выше" if r > 0 else "ниже"
                messages.append(f"После более долгого сна оценки энергии обычно {direction}. "
                                f"Корреляция r = {r:+.2f}, пар записей: {len(pairs)}. "
                                "По этой связи нельзя установить причину.")
    workdays = [d["steps"] for day, d in series.items() if day.weekday() < 5 and "steps" in d]
    weekends = [d["steps"] for day, d in series.items() if day.weekday() >= 5 and "steps" in d]
    if len(workdays) >= 5 and len(weekends) >= 4 and mean(workdays) > 0:
        change = (mean(weekends) / mean(workdays) - 1) * 100
        if abs(change) >= 10:
            messages.append(f"В среднем по выходным шагов на {abs(change):.0f}% "
                            f"{'больше' if change > 0 else 'меньше'}, чем в будни "
                            f"({len(weekends)} выходных и {len(workdays)} будних дней с записями).")
    if not messages:
        if len(pairs) < 10 or len(workdays) < 5 or len(weekends) < 4:
            messages.append("Для части наблюдений пока мало данных. Для проверки связи сна и энергии "
                            "нужно 10 совместных записей, для сравнения шагов — 5 будней и 4 выходных.")
        else:
            messages.append("За выбранный период выраженных закономерностей по заданным порогам не найдено.")
    return messages
