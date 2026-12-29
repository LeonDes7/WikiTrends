"""Retry policy for Wikimedia requests (Spec 02 design, "Retry policy" table)."""

from __future__ import annotations

import random
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from enum import StrEnum

BASE_BACKOFF_S = 5.0  # docs: "wait at least five seconds" when Retry-After is absent
MAX_BACKOFF_S = 300.0
MAX_RETRY_AFTER_S = 900.0


class Action(StrEnum):
    STORE = "store"
    NO_DATA = "no_data"  # 404: record, never write zeros, do not retry
    RETRY_AFTER = "retry_after"  # 429/503 with Retry-After
    BACKOFF = "backoff"  # 429/503 without it, other 5xx, transport errors
    FAIL = "fail"  # other 4xx: do not retry


_HTTP_OK_MIN, _HTTP_OK_MAX = 200, 299
_NOT_FOUND = 404
_RATE_LIMITED = {429, 503}
_SERVER_ERROR = 500


def classify(status: int, has_retry_after: bool) -> Action:
    if _HTTP_OK_MIN <= status <= _HTTP_OK_MAX:
        return Action.STORE
    if status == _NOT_FOUND:
        return Action.NO_DATA
    if status in _RATE_LIMITED:
        return Action.RETRY_AFTER if has_retry_after else Action.BACKOFF
    if status >= _SERVER_ERROR:
        return Action.BACKOFF
    return Action.FAIL


def parse_retry_after(value: str | None, now: datetime | None = None) -> float | None:
    """Seconds to wait from a ``Retry-After`` header (delta-seconds or HTTP-date), capped."""
    if value is None:
        return None
    value = value.strip()
    if value.isdigit():
        return min(float(value), MAX_RETRY_AFTER_S)
    try:
        when = parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=UTC)
    delta = (when - (now or datetime.now(UTC))).total_seconds()
    return min(max(delta, 0.0), MAX_RETRY_AFTER_S)


def backoff_s(attempt: int, rng: random.Random | None = None) -> float:
    """Exponential backoff with full jitter: uniform(0, min(cap, 5 * 2**(attempt-1))), >= 1 s."""
    ceiling = min(MAX_BACKOFF_S, BASE_BACKOFF_S * 2 ** max(attempt - 1, 0))
    return max(1.0, (rng or random).uniform(0, ceiling))
