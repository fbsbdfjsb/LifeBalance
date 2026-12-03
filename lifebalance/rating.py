from dataclasses import dataclass
from datetime import timedelta

from .storage import read_settings


POINTS_PER_GOAL = 50
DAILY_MAX = 2 * POINTS_PER_GOAL
WEEKLY_MAX = 7 * DAILY_MAX


@dataclass(frozen=True)
class Rating:
    steps: int
    sleep: int
    weekly: int

    @property
    def today(self):
        return self.steps + self.sleep


def week_start(day):
    return day - timedelta(days=day.weekday())


def goal_points(value, goal):
    if value is None or goal <= 0:
        return 0
    return int(POINTS_PER_GOAL * min(goal, max(0, value)) // goal)


def diary_rating(db, today, *, demo=False):
    settings = read_settings(db)
    today_key = today.isoformat()
    # Older profiles can still be read before their owner opens the updated app.
    has_snapshots = db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='rating_goals'"
    ).fetchone()
    goals = {}
    if has_snapshots and not demo:
        goals = {day: {"steps": steps, "sleep": sleep} for day, steps, sleep in db.execute(
            "SELECT day, steps, sleep FROM rating_goals WHERE day BETWEEN ? AND ?",
            (week_start(today).isoformat(), today_key),
        )}
    rows = db.execute("""
        SELECT day, kind, json_extract(payload, '$.value')
        FROM entries
        WHERE demo=? AND kind IN ('steps', 'sleep') AND day BETWEEN ? AND ?
        ORDER BY id
    """, (demo, week_start(today).isoformat(), today_key))
    points = {(day, kind): goal_points(value, goals.get(day, settings)[kind])
              for day, kind, value in rows}
    return Rating(points.get((today_key, "steps"), 0), points.get((today_key, "sleep"), 0),
                  sum(points.values()))
