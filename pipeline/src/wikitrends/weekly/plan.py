from datetime import UTC, date, datetime, timedelta
from typing import Literal

from .settings import PROFILE

WEEK = timedelta(weeks=1)
WAIT = timedelta(hours=PROFILE.completeness_hours)
Status = Literal["complete", "pending", "incomplete", "withheld"]


def monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


def days(start: date) -> tuple[date, ...]:
    if monday(start) != start:
        raise ValueError("Expected Monday")
    return tuple(start + timedelta(days=i) for i in range(PROFILE.top_base_per_week))


def last_final_week(now: datetime) -> date:
    if now.tzinfo is None:
        raise ValueError("Timezone required")
    return monday((now.astimezone(UTC) - WAIT).date()) - WEEK


def window(now: datetime) -> list[date]:
    return [last_final_week(now) - i * WEEK for i in reversed(range(PROFILE.window_weeks))]


def status(start: date, stored: set[date], now: datetime) -> Status:
    missing = set(days(start)) - stored
    if not missing:
        return "complete"
    if start > last_final_week(now):
        return "pending"
    return (
        "incomplete"
        if len(days(start)) - len(missing) >= PROFILE.min_days_to_publish
        else "withheld"
    )
