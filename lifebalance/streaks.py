from dataclasses import dataclass
from datetime import date, timedelta


@dataclass(frozen=True)
class Streak:
    current: int
    best: int
    logged_today: bool


def diary_streak(db, today, *, demo=False):
    rows = db.execute(
        "SELECT DISTINCT day FROM entries WHERE demo=? AND day<=? ORDER BY day",
        (demo, today.isoformat()),
    )
    previous = None
    run = best = 0
    one_day = timedelta(days=1)
    for (value,) in rows:
        day = date.fromisoformat(value)
        run = run + 1 if previous is not None and day - previous == one_day else 1
        best = max(best, run)
        previous = day

    current = run if previous in (today, today - one_day) else 0
    return Streak(current, best, previous == today)
