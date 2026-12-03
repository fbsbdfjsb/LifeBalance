import sqlite3
from contextlib import closing
from dataclasses import dataclass

from .rating import diary_rating
from .streaks import Streak, diary_streak


@dataclass(frozen=True)
class Friend:
    key: str
    name: str
    state: str
    streak: Streak | None = None
    weekly_points: int | None = None


class Friends:
    def __init__(self, accounts):
        self.accounts = accounts
        self.db = accounts.base.db
        with self.db:
            self.db.execute("""
                CREATE TABLE IF NOT EXISTS friendships (
                    first TEXT NOT NULL, second TEXT NOT NULL, sender TEXT NOT NULL,
                    accepted INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (first, second)
                )
            """)

    def _key(self, path):
        return "base" if path == self.accounts.path else path.stem

    def _active_key(self):
        store = self.accounts.active
        if store.demo or not store.user():
            raise ValueError("Друзья доступны в личном режиме.")
        return self._key(self.accounts.active_path)

    def _pair(self, other):
        return tuple(sorted((self._active_key(), other)))

    def invite(self, email):
        sender = self._active_key()
        path = self.accounts._find(email.strip().casefold())
        if path is None:
            raise ValueError("Аккаунт с этой почтой не найден в этой копии LifeBalance.")
        other = self._key(path)
        if other == sender:
            raise ValueError("Нельзя добавить свой аккаунт.")
        with self.db:
            inserted = self.db.execute(
                "INSERT OR IGNORE INTO friendships (first, second, sender) VALUES (?, ?, ?)",
                (*self._pair(other), sender),
            )
            if not inserted.rowcount:
                raise ValueError("Такой запрос уже есть или вы уже друзья.")

    def accept(self, other):
        with self.db:
            changed = self.db.execute(
                "UPDATE friendships SET accepted=1 WHERE first=? AND second=? AND sender=? AND accepted=0",
                (*self._pair(other), other),
            )
            if not changed.rowcount:
                raise ValueError("Этот запрос уже недоступен.")

    def remove(self, other):
        with self.db:
            self.db.execute("DELETE FROM friendships WHERE first=? AND second=?", self._pair(other))

    def list(self, today):
        active = self._active_key()
        friends = []
        rows = self.db.execute(
            "SELECT first, second, sender, accepted FROM friendships WHERE first=? OR second=?",
            (active, active),
        )
        for first, second, sender, accepted in rows:
            other = second if first == active else first
            state = "friend" if accepted else "outgoing" if sender == active else "incoming"
            path = self.accounts.path if other == "base" else self.accounts.folder / f"{other}.sqlite3"
            if not path.is_file():
                continue
            with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
                user = db.execute("SELECT name FROM user_profile WHERE id=1").fetchone()
                if user:
                    streak = diary_streak(db, today) if accepted else None
                    weekly = diary_rating(db, today).weekly if accepted else None
                    friends.append(Friend(other, user[0], state, streak, weekly))
        return friends
