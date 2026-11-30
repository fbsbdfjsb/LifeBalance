import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path

from lifebalance.storage import DEFAULTS, Store


class StorageTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "test.sqlite3"
        self.today = date(2026, 11, 26)
        self.store = Store(self.path, today=self.today - timedelta(days=7))
        self.addCleanup(lambda: self.store.db.close())

    def test_persistence_and_daily_replacement(self):
        self.store.add(self.today, "water", {"value": 250})
        self.store.add(self.today, "water", {"value": 250})
        self.store.add(self.today, "steps", {"value": 1000})
        self.store.add(self.today, "steps", {"value": 9000})
        self.store.save_settings(DEFAULTS | {"steps": 9500})
        self.store.set_task(self.today, "walk", "done")
        self.store.db.close()
        self.store = Store(self.path)
        self.assertEqual(self.store.series(self.today, self.today)[self.today], {"steps": 9000, "water": 500})
        self.assertEqual(self.store.settings()["steps"], 9500)
        self.assertEqual(self.store.states(self.today), {"walk": "done"})

    def test_sleep_timer_restores_and_records_on_wakeup_date(self):
        start = datetime(2026, 11, 25, 23, 30)
        end = datetime(2026, 11, 26, 7, 15)
        self.store.start_sleep(start)
        self.store.db.close()
        self.store = Store(self.path)
        self.assertEqual(self.store.sleep_started(), start)
        self.assertEqual(self.store.finish_sleep(end), 465)
        self.assertEqual(self.store.entries(end.date())[0][2],
                         {"start": 1410, "end": 435, "value": 465})
        self.assertIsNone(self.store.sleep_started())

    def test_sleep_timer_keeps_pending_mark_on_conflict(self):
        start = datetime(2026, 11, 26, 8, 30)
        self.store.start_sleep(start)
        self.store.add(start.date(), "sleep", {"start": 60, "end": 120, "value": 60})
        with self.assertRaises(ValueError):
            self.store.finish_sleep(start)
        with self.assertRaises(FileExistsError):
            self.store.finish_sleep(start + timedelta(minutes=30))
        self.assertEqual(self.store.sleep_started(), start)
        self.assertEqual(self.store.finish_sleep(start + timedelta(minutes=30), replace=True), 30)
        self.store.demo = True
        self.assertIsNone(self.store.sleep_started())

    def test_custom_food_is_reusable_and_saved_macros_are_independent(self):
        name, data = self.store.add_custom_food("  Домашний йогурт  ", "Продукты", 150, [60, 3, 2, 6])
        self.assertEqual(name, "Домашний йогурт")
        with self.assertRaises(ValueError):
            self.store.add_custom_food("ДОМАШНИЙ ЙОГУРТ", "Продукты", 150, [60, 3, 2, 6])
        with self.assertRaises(ValueError):
            self.store.add_custom_food("Банан", "Продукты", 100, [60, 3, 2, 6])
        with self.assertRaises(ValueError):
            self.store.add_custom_food("Ошибка", "Блюда", 150, [600, 70, 60, 10])
        self.store.add(self.today, "food", {"meal": "Завтрак", "items": [[name, data[1], data[2]], ["Банан", 100]]})
        self.store.demo = True
        self.assertNotIn(name, self.store.catalog("food"))
        self.store.db.close()
        self.store = Store(self.path)
        self.assertEqual(self.store.catalog("food")[name], data)
        self.assertEqual(self.store.series(self.today, self.today)[self.today]["food"], 179)

    def test_meal_edits_replace_only_changed_meals_atomically(self):
        breakfast = {"meal": "Завтрак", "items": [["Банан", 100]]}
        lunch = {"meal": "Обед", "items": [["Рис варёный", 100]]}
        self.store.add(self.today, "food", breakfast)
        self.store.add(self.today, "food", breakfast)
        self.store.add(self.today, "food", lunch)
        previous = [(entry_id, data) for entry_id, _, data in self.store.entries(self.today)]
        self.store.save_meals(self.today, previous, {"Завтрак": [["Банан", 100]]})
        updated = self.store.entries(self.today)
        self.assertEqual([data for _, _, data in updated], [lunch, breakfast])
        self.assertEqual(updated[0][0], previous[-1][0])
        with self.assertRaises(ValueError):
            self.store.save_meals(self.today, previous, {"Обед": [], "Завтрак": []})
        self.assertEqual(self.store.entries(self.today), updated)
        self.store.save_meals(self.today, [(entry_id, data) for entry_id, _, data in updated], {"Завтрак": []})
        self.assertEqual(self.store.entries(self.today), updated[:1])

    def test_templates_and_repeat_preserve_payload(self):
        yesterday = self.today - timedelta(days=1)
        payload = {"meal": "Завтрак", "items": [["Банан", 120]]}
        self.store.add(yesterday, "food", payload)
        self.store.save_template("food", "Утро", payload)
        self.assertEqual(self.store.previous(self.today, "food", "Завтрак"), payload)
        self.assertIsNone(self.store.previous(self.today, "food", "Обед"))
        self.store.add(self.today, "food", self.store.templates("food")["Утро"])
        self.assertEqual(self.store.entries(self.today)[0][2], payload)
        self.store.remove(self.store.entries(self.today)[0][0])
        self.assertEqual(self.store.entries(self.today), [])

    def test_rescheduling_is_persistent_and_can_be_repeated(self):
        yesterday = self.today - timedelta(days=1)
        tomorrow = self.today + timedelta(days=1)
        self.assertIn((yesterday, "training"), list(self.store.missed(self.today, [2])))
        self.store.reschedule(yesterday, self.today)
        key = f"training:{yesterday}"
        with self.assertRaises(ValueError):
            self.store.reschedule(yesterday, tomorrow)
        self.assertEqual(self.store.states(yesterday), {"training": "moved"})
        self.store.reschedule(self.today, tomorrow, key)
        self.assertEqual(self.store.states(tomorrow), {key: "pending"})
        self.assertEqual(self.store.states(self.today), {key: "moved"})

    def test_missed_ignores_dates_before_tracking(self):
        first_day = self.today - timedelta(days=7)
        self.assertEqual(list(self.store.missed(first_day, list(range(7)))), [])

    def test_demo_is_isolated_and_idempotent(self):
        self.store.add(self.today, "water", {"value": 7})
        self.store.load_demo(self.today)
        count = len(self.store.entries(self.today))
        self.assertGreater(count, 3)
        self.store.load_demo(self.today)
        self.assertEqual(len(self.store.entries(self.today)), count)
        self.store.demo = False
        self.assertEqual(self.store.entries(self.today)[0][2], {"value": 7})
