MIN_AGE = 19
MAX_AGE = 78
MIN_CALORIES = 1200

ACTIVITY_LEVELS = (
    ("Преимущественно сидячий день", 1.4, 0.8),
    ("Регулярные прогулки или лёгкие тренировки", 1.6, 1.0),
    ("Активный день или регулярные тренировки", 1.8, 1.2),
    ("Тяжёлая физическая работа или интенсивные тренировки", 2.0, 1.4),
)

WEIGHT_GOALS = {
    "maintain": ("Поддерживать вес", 0),
    "lose": ("Снизить вес", -1),
    "gain": ("Набрать вес", 1),
}

MACRO_LABELS = ("Белки", "Жиры", "Углеводы")


def maintenance_calories(age, height, weight, sex_offset, activity):
    """Estimate maintenance calories using Mifflin–St Jeor and an activity factor."""
    if not MIN_AGE <= age <= MAX_AGE:
        raise ValueError(f"Укажите возраст от {MIN_AGE} до {MAX_AGE} лет.")
    if not 120 <= height <= 230:
        raise ValueError("Укажите рост от 120 до 230 см.")
    if not 35 <= weight <= 350:
        raise ValueError("Укажите вес от 35 до 350 кг.")
    if sex_offset not in (-161, 5) or activity not in {factor for _, factor, _ in ACTIVITY_LEVELS}:
        raise ValueError("Выберите вариант формулы и уровень активности.")
    resting = 10 * weight + 6.25 * height - 5 * age + sex_offset
    calories = 50 * round(resting * activity / 50)
    if calories < MIN_CALORIES:
        raise ValueError("Для этих данных дневная цель недоступна в калькуляторе.")
    return calories


def macro_targets(calories, weight, protein_per_kg):
    protein = max(protein_per_kg * weight, calories * 0.10 / 4)
    protein_share = protein * 4 / calories
    if protein_share > 0.35:
        raise ValueError("Для этих данных не удалось подобрать БЖУ в пределах справочных диапазонов.")

    # Aim near the middle of the carbohydrate range and keep fat within 20–35%.
    fat_share = min(0.35, max(0.20, 1 - 0.55 - protein_share))
    fat = calories * fat_share / 9
    carbs = (calories - protein * 4 - fat * 9) / 4
    return [round(grams) for grams in (protein, fat, carbs)]


def build_plan(age, height, weight, sex_offset, activity, goal):
    maintenance = maintenance_calories(age, height, weight, sex_offset, activity)
    if goal not in WEIGHT_GOALS:
        raise ValueError("Выберите цель по весу.")
    if goal == "lose" and weight / (height / 100) ** 2 < 18.5:
        raise ValueError("При низком весе расчёт для снижения веса недоступен. Выберите другую цель.")

    direction = WEIGHT_GOALS[goal][1]
    # Start with a modest change, capped at 300 kcal per day.
    adjustment = min(300, 50 * round(maintenance * 0.1 / 50))
    calories = maintenance + direction * adjustment
    if calories < MIN_CALORIES:
        raise ValueError("Цель для снижения веса получилась слишком низкой для калькулятора.")

    protein_per_kg = next(protein for _, factor, protein in ACTIVITY_LEVELS if factor == activity)
    if direction:
        protein_per_kg = round(protein_per_kg + 0.2, 1)
    return {
        "calories": calories,
        "grams": macro_targets(calories, weight, protein_per_kg),
        "goal": goal,
        "maintenance_calories": maintenance,
        "protein_per_kg": protein_per_kg,
    }


def saved_macro_targets(settings):
    plan = settings.get("macro_targets")
    if isinstance(plan, dict) and plan.get("calories") == settings["food"]:
        return plan["grams"]
    return None
