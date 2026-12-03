import json
import hashlib
import re
import secrets
import sqlite3
from datetime import date, datetime, timedelta
from random import Random

from .catalog import CATALOGS, searchable
from .health import GOALS, MEALS, aggregate, nutrition, sleep_minutes, validate_nutrition


START_PAGES = ("Мой день", "Дневник здоровья", "Аналитика")
DEFAULTS = dict(GOALS, weekdays=[0, 2, 4], walk_time="09:00",
                training_time="18:00", sleep_time="22:30", start_page=0)


def read_settings(db):
    row = db.execute("SELECT data FROM settings WHERE id=1").fetchone()
    return DEFAULTS | (json.loads(row[0]) if row else {})


class Store:
    def __init__(self, path, *, today=None):
        self.db = sqlite3.connect(path)
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS entries (
                id INTEGER PRIMARY KEY, demo INTEGER NOT NULL, day TEXT NOT NULL,
                kind TEXT NOT NULL, payload TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS entries_day ON entries(demo, day, kind);
            CREATE TABLE IF NOT EXISTS catalog (
                kind TEXT NOT NULL, name TEXT NOT NULL, data TEXT NOT NULL,
                PRIMARY KEY (kind, name));
            CREATE TABLE IF NOT EXISTS custom_foods (
                demo INTEGER NOT NULL, name_key TEXT NOT NULL, name TEXT NOT NULL, data TEXT NOT NULL,
                PRIMARY KEY (demo, name_key));
            CREATE TABLE IF NOT EXISTS sleep_timer (
                demo INTEGER PRIMARY KEY, started TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS settings (id INTEGER PRIMARY KEY, data TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS rating_goals (
                day TEXT PRIMARY KEY NOT NULL, steps INTEGER NOT NULL, sleep INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS user_profile (
                id INTEGER PRIMARY KEY CHECK (id=1), name TEXT NOT NULL,
                email TEXT NOT NULL, password_salt TEXT NOT NULL, password_hash TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS tasks (
                demo INTEGER, day TEXT, key TEXT, state TEXT,
                PRIMARY KEY (demo, day, key));
            CREATE TABLE IF NOT EXISTS templates (
                demo INTEGER, kind TEXT, name TEXT, payload TEXT,
                PRIMARY KEY (demo, kind, name));
        """)
        self.demo = False
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO settings VALUES (2, ?)",
                            ((today or date.today()).isoformat(),))
            goals = self.settings()
            self.db.execute("""
                INSERT OR IGNORE INTO rating_goals (day, steps, sleep)
                SELECT DISTINCT day, ?, ? FROM entries WHERE demo=0 AND kind IN ('steps', 'sleep')
            """, (goals["steps"], goals["sleep"]))

    def user(self):
        row = self.db.execute("SELECT name, email FROM user_profile WHERE id=1").fetchone()
        return dict(zip(("name", "email"), row)) if row else None

    def check_credentials(self, email, password):
        row = self.db.execute("SELECT email, password_salt, password_hash FROM user_profile WHERE id=1").fetchone()
        if not row or email.strip().casefold() != row[0] or not self._matches_password(password, row[1], row[2]):
            raise ValueError("Неверная почта или пароль.")

    @staticmethod
    def validate_profile(name, email):
        name = " ".join(name.split())
        email = email.strip().casefold()
        if not 1 <= len(name) <= 100:
            raise ValueError("Введите имя длиной от 1 до 100 символов.")
        if len(email) > 254 or not re.fullmatch(r"[^\s@]+@[^\s@.]+(?:\.[^\s@.]+)+", email):
            raise ValueError("Введите корректную электронную почту, например name@example.com.")
        return name, email

    @classmethod
    def validate_registration(cls, name, email, password, confirmation):
        name, email = cls.validate_profile(name, email)
        if not 8 <= len(password) <= 128 or not password.strip():
            raise ValueError("Пароль должен содержать от 8 до 128 символов.")
        if password != confirmation:
            raise ValueError("Пароли не совпадают.")
        return name, email

    @staticmethod
    def _password_hash(password, salt):
        return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), 600_000).hex()

    def _matches_password(self, password, salt, digest):
        return secrets.compare_digest(self._password_hash(password, salt), digest)

    def update_profile(self, name, email, password):
        name, email = self.validate_profile(name, email)
        row = self.db.execute("SELECT password_salt, password_hash FROM user_profile WHERE id=1").fetchone()
        if not row or not self._matches_password(password, *row):
            raise ValueError("Проверьте пароль профиля.")
        with self.db:
            self.db.execute("UPDATE user_profile SET name=?, email=? WHERE id=1", (name, email))

    def register_user(self, name, email, password, confirmation, *, preferences=None):
        name, email = self.validate_registration(name, email, password, confirmation)
        salt = secrets.token_hex(16)
        digest = self._password_hash(password, salt)
        try:
            with self.db:
                self.db.execute("INSERT INTO user_profile (id, name, email, password_salt, password_hash) "
                                "VALUES (1, ?, ?, ?, ?)", (name, email, salt, digest))
                if preferences is not None:
                    self._write_settings(preferences)
        except sqlite3.IntegrityError as error:
            raise ValueError("На этом компьютере уже зарегистрирован профиль.") from error

    def catalog(self, kind):
        with self.db:
            self.db.executemany("INSERT OR IGNORE INTO catalog VALUES (?, ?, ?)",
                                ((kind, name, json.dumps(data, ensure_ascii=False))
                                 for name, data in CATALOGS[kind].items()))
        rows = self.db.execute("SELECT name, data FROM catalog WHERE kind=?", (kind,))
        items = {name: json.loads(data) for name, data in rows}
        if kind == "food":
            custom = self.db.execute("SELECT name, data FROM custom_foods WHERE demo=?", (self.demo,))
            items.update((name, json.loads(data)) for name, data in custom)
        return items

    def add_custom_food(self, name, category, portion, nutrition):
        name = " ".join(name.split())
        if not name or len(name) > 100:
            raise ValueError("Введите название длиной от 1 до 100 символов.")
        if category not in ("Блюда", "Продукты") or not 1 <= portion <= 10000:
            raise ValueError("Укажите категорию и порцию от 1 до 10 000 г.")
        validate_nutrition(nutrition)
        key = searchable(name)
        if any(searchable(built_in) == key for built_in in CATALOGS["food"]):
            raise ValueError("Такое название уже есть в каталоге.")
        data = [category, portion, list(nutrition)]
        try:
            with self.db:
                self.db.execute("INSERT INTO custom_foods VALUES (?, ?, ?, ?)",
                                (self.demo, key, name, json.dumps(data, ensure_ascii=False)))
        except sqlite3.IntegrityError as error:
            raise ValueError("Своё блюдо или продукт с таким названием уже добавлены.") from error
        return name, data

    def settings(self):
        return read_settings(self.db)

    def save_settings(self, data):
        with self.db:
            self._write_settings(data)

    def _write_settings(self, data):
        self.db.execute("INSERT OR REPLACE INTO settings VALUES (1, ?)", (json.dumps(data),))

    def _insert(self, day, kind, payload):
        if kind in ("sleep", "steps", "energy", "mood"):
            self.db.execute("DELETE FROM entries WHERE demo=? AND day=? AND kind=?",
                            (self.demo, day.isoformat(), kind))
        self.db.execute("INSERT INTO entries(demo, day, kind, payload) VALUES (?, ?, ?, ?)",
                        (self.demo, day.isoformat(), kind, json.dumps(payload, ensure_ascii=False)))
        if not self.demo and kind in ("steps", "sleep"):
            goals = self.settings()
            self.db.execute("INSERT OR IGNORE INTO rating_goals VALUES (?, ?, ?)",
                            (day.isoformat(), goals["steps"], goals["sleep"]))

    def add(self, day, kind, payload):
        with self.db:
            self._insert(day, kind, payload)

    def save_meals(self, day, previous, changed):
        if not changed:
            return
        for meal, items in changed.items():
            if meal not in MEALS:
                raise ValueError("Выберите приём пищи.")
            nutrition(items)
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            current = [(entry_id, data) for entry_id, kind, data in self.entries(day) if kind == "food"]
            for meal, items in changed.items():
                before = [(entry_id, data) for entry_id, data in previous if data["meal"] == meal]
                matching = [(entry_id, data) for entry_id, data in current if data["meal"] == meal]
                if matching != before:
                    raise ValueError("Этот приём пищи изменился. Откройте питание заново.")
                self.db.executemany("DELETE FROM entries WHERE id=?",
                                    ((entry_id,) for entry_id, _ in matching))
                if items:
                    self._insert(day, "food", {"meal": meal, "items": items})

    def sleep_started(self):
        row = self.db.execute("SELECT started FROM sleep_timer WHERE demo=?", (self.demo,)).fetchone()
        return datetime.fromisoformat(row[0]) if row else None

    def start_sleep(self, now):
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO sleep_timer VALUES (?, ?)", (self.demo, now.isoformat()))

    def cancel_sleep(self):
        with self.db:
            self.db.execute("DELETE FROM sleep_timer WHERE demo=?", (self.demo,))

    def finish_sleep(self, now, *, replace=False):
        with self.db:
            # Reserve the write transaction before reading the pending timer.
            self.db.execute("BEGIN IMMEDIATE")
            start = self.sleep_started()
            if start is None:
                raise ValueError("Сначала отметьте начало сна.")
            first = start.replace(second=0, microsecond=0)
            last = now.replace(second=0, microsecond=0)
            duration = (last - first) // timedelta(minutes=1)
            if not 0 < duration < 1440:
                raise ValueError("Для быстрой записи нужен интервал от 1 минуты до 24 часов. "
                                 "Можно сбросить отметку и добавить сон в дневнике.")
            if not replace and any(kind == "sleep" for _, kind, _ in self.entries(now.date())):
                raise FileExistsError("За сегодня уже есть запись сна.")
            payload = {"start": start.hour * 60 + start.minute,
                       "end": now.hour * 60 + now.minute, "value": duration}
            self._insert(now.date(), "sleep", payload)
            self.db.execute("DELETE FROM sleep_timer WHERE demo=?", (self.demo,))
            return duration

    def entries(self, day):
        rows = self.db.execute("SELECT id, kind, payload FROM entries WHERE demo=? AND day=? ORDER BY id",
                               (self.demo, day.isoformat()))
        return [(i, kind, json.loads(payload)) for i, kind, payload in rows]

    def remove(self, entry_id):
        with self.db:
            self.db.execute("DELETE FROM entries WHERE id=? AND demo=?", (entry_id, self.demo))

    def series(self, start, end):
        rows = self.db.execute("SELECT day, kind, payload FROM entries WHERE demo=? AND day BETWEEN ? AND ? ORDER BY day, id",
                               (self.demo, start.isoformat(), end.isoformat()))
        groups = {}
        for day, kind, data in rows:
            groups.setdefault(date.fromisoformat(day), []).append((kind, json.loads(data)))
        return {day: aggregate(entries) for day, entries in groups.items()}

    def previous(self, day, kind, meal=None):
        rows = self.db.execute("SELECT payload FROM entries WHERE demo=? AND kind=? AND day<? ORDER BY day DESC, id DESC",
                               (self.demo, kind, day.isoformat()))
        for (payload,) in rows:
            data = json.loads(payload)
            if meal is None or data.get("meal") == meal:
                return data
        return None

    def previous_meals(self, day):
        rows = self.db.execute(
            "SELECT DISTINCT json_extract(payload, '$.meal') FROM entries WHERE demo=? AND kind='food' AND day<?",
            (self.demo, day.isoformat()))
        available = {name for (name,) in rows}
        return [meal for meal in MEALS if meal in available]

    def templates(self, kind):
        rows = self.db.execute("SELECT name, payload FROM templates WHERE demo=? AND kind=? ORDER BY name",
                               (self.demo, kind))
        return {name: json.loads(payload) for name, payload in rows}

    def save_template(self, kind, name, data):
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO templates VALUES (?, ?, ?, ?)",
                            (self.demo, kind, name, json.dumps(data, ensure_ascii=False)))

    def states(self, day):
        return dict(self.db.execute("SELECT key, state FROM tasks WHERE demo=? AND day=?",
                                    (self.demo, day.isoformat())))

    def _set_task(self, day, key, state):
        self.db.execute("INSERT OR REPLACE INTO tasks VALUES (?, ?, ?, ?)",
                            (self.demo, day.isoformat(), key, state))

    def set_task(self, day, key, state):
        with self.db:
            self._set_task(day, key, state)

    def reschedule(self, source, target, key="training"):
        if target <= source:
            raise ValueError("Выберите более позднюю дату.")
        with self.db:
            if self.states(source).get(key) in ("done", "moved"):
                raise ValueError("Эта тренировка уже выполнена или перенесена.")
            new_key = key if key.startswith("training:") else f"training:{source.isoformat()}"
            self._set_task(source, key, "moved")
            self._set_task(target, new_key, "pending")

    def missed(self, today, weekdays):
        if self.demo:
            first = self.db.execute("SELECT MIN(day) FROM entries WHERE demo=1").fetchone()[0]
            start = date.fromisoformat(first) if first else today
        else:
            start = date.fromisoformat(self.db.execute("SELECT data FROM settings WHERE id=2").fetchone()[0])
        for offset in range(1, min(7, (today - start).days) + 1):
            day = today - timedelta(days=offset)
            states = self.states(day)
            keys = (["training"] if day.weekday() in weekdays else []) + [
                key for key in states if key.startswith("training:")]
            for key in keys:
                if states.get(key) not in ("done", "moved") and not any(
                    kind == "training" for _, kind, _ in self.entries(day)
                ):
                    yield day, key

    def load_demo(self, today):
        if self.db.execute("SELECT 1 FROM entries WHERE demo=1 LIMIT 1").fetchone():
            self.demo = True
            return
        previous = self.demo
        self.demo = True
        rng = Random(17)
        try:
            with self.db:
                for offset in range(90, -1, -1):
                    day = today - timedelta(days=offset)
                    sleep = rng.randint(365, 530)
                    end = (1380 + sleep) % 1440
                    self._insert(day, "sleep", {"start": 1380, "end": end,
                                                "value": sleep_minutes(1380, end)})
                    self._insert(day, "steps", {"value": rng.randint(6500, 11000) - 1800*(day.weekday() >= 5)})
                    self._insert(day, "energy", {"value": min(10, round(sleep/65) + rng.randint(-1, 1))})
                    self._insert(day, "mood", {"value": rng.randint(5, 9)})
                    self._insert(day, "food", {"meal": "Завтрак", "items": [["Овсяные хлопья (сухие)", 70], ["Банан", 120]]})
                    if day.weekday() in (0, 2, 4) and offset > 1:
                        self._insert(day, "training", {"name": "Силовая тренировка", "value": 45,
                                                       "exercises": [["Приседания", 3, 12]]})
        except Exception:
            self.demo = previous
            raise
