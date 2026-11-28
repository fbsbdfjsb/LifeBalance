import unittest
from datetime import date, timedelta

from lifebalance.health import aggregate, goal_progress, nutrition, observations, period_ranges, plan, sleep_minutes
from lifebalance.storage import DEFAULTS
from lifebalance.catalog import PRESETS


class HealthTests(unittest.TestCase):
    def test_sleep_crosses_midnight(self):
        self.assertEqual(sleep_minutes(23*60+30, 7*60), 450)
        self.assertEqual(sleep_minutes(60, 125), 65)

    def test_invalid_sleep(self):
        for start, end in [(0, 0), (-1, 120), (12, 1440)]:
            with self.subTest(start=start, end=end), self.assertRaises(ValueError):
                sleep_minutes(start, end)

    def test_nutrition_and_daily_aggregation(self):
        self.assertEqual(nutrition([("Рис варёный", 200)]), (260, 5.4, .6, 56))
        day = aggregate([("food", {"items": [["Рис варёный", 200]]}),
                         ("food", {"items": [["Банан", 100]]}),
                         ("water", {"value": 250}), ("water", {"value": 500})])
        self.assertEqual(day["food"], 349)
        self.assertEqual(day["water"], 750)
        self.assertAlmostEqual(day["macros"][1], 6.5)

    def test_prepared_portions_match_recipes_and_scale(self):
        for name, (_, ingredients) in PRESETS.items():
            with self.subTest(name=name):
                grams = sum(weight for _, weight in ingredients)
                default_totals = nutrition(ingredients)
                double_totals = nutrition([(name, 2 * grams)])
                for computed, expected in zip(double_totals, default_totals):
                    self.assertAlmostEqual(computed, 2 * expected)

    def test_invalid_food(self):
        for name, weight in [("Неизвестный продукт", 100), ("Банан", 0), ("Банан", float("nan"))]:
            with self.subTest(name=name, weight=weight), self.assertRaises(ValueError):
                nutrition([(name, weight)])

    def test_progress_counts_only_recorded_values(self):
        series = {date(2026, 11, 26): {"steps": 8000, "sleep": 300, "water": 0, "food": 3000, "energy": 9}}
        self.assertEqual(goal_progress(series, DEFAULTS), (50, 2))
        self.assertEqual(goal_progress({}, DEFAULTS), (None, 0))

    def test_periods_are_inclusive_and_disjoint(self):
        end = date(2026, 1, 3)
        for days in (7, 30, 365):
            current, prior = period_ranges(end, days)
            self.assertEqual((current[1] - current[0]).days + 1, days)
            self.assertEqual((prior[1] - prior[0]).days + 1, days)
            self.assertEqual(current[0] - prior[1], timedelta(days=1))

    def test_plan_uses_schedule(self):
        monday = date(2026, 11, 23)
        self.assertEqual([key for key, _, _ in plan(monday, DEFAULTS)], ["walk", "training", "sleep"])
        self.assertNotIn("training", [key for key, _, _ in plan(monday + timedelta(days=1), DEFAULTS)])

    def test_observations_handle_correlation_and_weekends(self):
        start = date(2026, 11, 2)
        series = {}
        for i in range(14):
            day = start + timedelta(days=i)
            series[day] = {"sleep": 360 + i*20, "energy": 1 + i//2,
                           "steps": 6000 if day.weekday() >= 5 else 8000}
        sleep, weekends = observations(series)
        self.assertIn("нельзя установить причину", sleep)
        self.assertIn("25%", weekends)
        self.assertIn("мало данных", observations({})[0])

    def test_constant_series(self):
        series = {date(2026, 11, i): {"sleep": 480, "energy": 7, "steps": 8000} for i in range(1, 22)}
        self.assertIn("выраженных закономерностей", observations(series)[0])
