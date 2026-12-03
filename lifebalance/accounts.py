import re
import sqlite3
from contextlib import closing
from pathlib import Path
from uuid import uuid4

from .storage import DEFAULTS, Store
from .friends import Friends


PROFILE_FILENAME = re.compile(r"[0-9a-f]{32}\.sqlite3")


class Accounts:
    def __init__(self, path):
        self.path = Path(path)
        self.folder = self.path.with_name(self.path.name + ".profiles")
        self.base = Store(self.path)
        self.active = self.base
        self.active_path = self.path
        self.demo_store = None
        self.friends = Friends(self)

    def close(self):
        self.end_demo()
        if self.active is not self.base:
            self.active.db.close()
        self.base.db.close()

    def sign_out(self):
        self.end_demo()
        self._activate(self.base)
        self.base.demo = False

    def start_demo(self, today):
        if self.demo_store is None:
            store = Store(":memory:", today=today)
            try:
                store.save_settings(DEFAULTS | {"food": 2250})
                store.load_demo(today)
            except Exception:
                store.db.close()
                raise
            self.demo_store = store
        return self.demo_store

    def end_demo(self):
        if self.demo_store is not None:
            self.demo_store.db.close()
            self.demo_store = None

    def _activate(self, store, path=None):
        if self.active is not self.base and self.active is not store:
            self.active.db.close()
        self.active = store
        self.active_path = self.path if path is None else path

    def _find(self, email):
        user = self.base.user()
        if user and user["email"] == email:
            return self.path
        for path in self.folder.glob("*.sqlite3"):
            if not PROFILE_FILENAME.fullmatch(path.name):
                continue
            with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
                exists = db.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='user_profile'").fetchone()
                row = db.execute("SELECT 1 FROM user_profile WHERE email=?", (email,)).fetchone() if exists else None
            if row:
                return path
        return None

    def sign_in(self, email, password):
        path = self._find(email.strip().casefold())
        if path is None:
            raise ValueError("Неверная почта или пароль.")
        is_base = path == self.path
        store = self.base if is_base else Store(path)
        try:
            store.check_credentials(email, password)
            self._activate(store, path)
        except Exception:
            if not is_base:
                store.db.close()
            raise

    def registration_settings(self):
        return DEFAULTS.copy() if self.base.user() else self.base.settings()

    def validate_registration(self, *credentials):
        _, email = self.base.validate_registration(*credentials)
        if self._find(email) is not None:
            raise ValueError("Аккаунт с этой почтой уже есть. Войдите с этой почтой.")

    def register_user(self, *credentials, preferences):
        self.validate_registration(*credentials)
        if not self.base.user():
            self.base.register_user(*credentials, preferences=preferences)
            self._activate(self.base)
            return
        self.folder.mkdir(exist_ok=True)
        filename = f"{uuid4().hex}.sqlite3"
        path = self.folder / filename
        store = Store(path)
        try:
            store.register_user(*credentials, preferences=preferences)
            self._activate(store, path)
        except Exception:
            store.db.close()
            raise

    def update_profile(self, name, email, password):
        _, email = self.base.validate_profile(name, email)
        found = self._find(email)
        if found is not None and email != self.active.user()["email"]:
            raise ValueError("Эта почта уже используется в другом аккаунте.")
        self.active.update_profile(name, email, password)
