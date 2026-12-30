"""One physical HTTP attempt per call. Retries share the client's host limiter."""

import datetime as dt
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Literal

from pydantic import BaseModel

from wikitrends.bronze.writer import BronzeWriter
from wikitrends.http import WikimediaClient
from wikitrends.ops.gap_ledger import GapLedger
from wikitrends.sources import contracts as c
from wikitrends.sources import top_api

from .plan import days
from .settings import PROFILE, PROJECT

SERVER_ERROR = 500
RATE_LIMIT = 429


class Day(BaseModel):
    schema_version: Literal[1] = 1
    date: dt.date
    status: Literal["stored", "missing", "rejected"]
    http_status: int | None
    attempts: int
    rows: int | None
    object_key: str | None
    requested_at: dt.datetime
    run_id: str
    payload: dict[str, object] | str | None
    previous_titles: list[str] = []


@dataclass
class Counts:
    top_requests: int = 0
    top_retries: int = 0
    resolution_requests: int = 0
    resolution_retries: int = 0
    http_429: int = 0
    http_5xx: int = 0
    rate_limit_retries: int = 0
    rate_limit_backoffs: int = 0
    retry_recoveries: int = 0
    recovered_dates: list[str] = field(default_factory=list)
    weeks_revised: int = 0
    weeks_withheld: int = 0
    days_stored: int = 0
    days_missing: int = 0
    days_rejected: int = 0
    weeks_published: int = 0
    records_published: int = 0
    bytes_published: int = 0
    reason: str = "complete"

    def __post_init__(self) -> None:
        self._pending_limit = False

    def observe_wait(self, delay: float) -> None:
        """Count at most one observed positive pacing wait after each 429."""
        if delay > 0 and self._pending_limit:
            self.rate_limit_backoffs += 1
            self._pending_limit = False

    def recovered(self, old: Day | None, day: dt.date, attempt: int) -> None:
        self.retry_recoveries += int(attempt > 1)
        if old and old.status != "stored":
            self.recovered_dates.append(day.isoformat())

    def response(self, status: int | None) -> None:
        self._pending_limit = status == RATE_LIMIT
        self.http_429 += int(self._pending_limit)
        self.http_5xx += int(status is not None and SERVER_ERROR <= status < SERVER_ERROR + 100)


@dataclass
class Source:
    client: WikimediaClient
    writer: BronzeWriter
    ledger: GapLedger
    counts: Counts
    tick: Callable[[], None]


def collect(
    source: Source,
    start: dt.date,
    records: dict[dt.date, Day],
    *,
    refresh: bool = False,
    mode: Literal["standard", "scheduled", "repair"] = "standard",
) -> None:
    before = source.counts.top_requests
    dates = days(start)
    for day in dates:
        c.check_day(day)
    for day in dates:
        old = records.get(day)
        if (
            old
            and old.status == "stored"
            and not refresh
            and (mode == "standard" or (old.rows or 0) >= PROFILE.min_articles_per_day)
        ):
            continue
        retries = 0 if mode == "repair" else PROFILE.top_retry_per_week // PROFILE.top_base_per_week
        limited = False
        for attempt in range(1, 2 + retries):
            source.tick()
            if source.counts.top_requests >= PROFILE.backfill_top_cap:
                source.counts.reason = "budget_exhausted"
                return
            source.counts.rate_limit_retries += int(limited)
            record = top_api.fetch_day(
                source.client, source.writer, source.ledger, PROJECT, day, refresh=True
            )
            limited = record.status == RATE_LIMIT
            source.counts.response(record.status)
            source.counts.top_requests += 1
            source.counts.top_retries += int(attempt > 1)
            if record.outcome in ("stored", "contract_violation") or (
                record.status not in (0, 404, 429) and record.status < SERVER_ERROR
            ):
                break
        result: Literal["stored", "missing", "rejected"] = "missing"
        rows = None
        if record.outcome == "stored":
            rows = len(c.top(record.body, PROJECT, day).articles)
            result = (
                "rejected"
                if mode != "standard" and rows < PROFILE.min_articles_per_day
                else "stored"
            )
            if result == "stored":
                source.counts.recovered(old, day, attempt)
            source.counts.days_stored += int(result == "stored")
            source.counts.days_rejected += int(result == "rejected")
        elif record.outcome == "contract_violation":
            result = "rejected"
            source.counts.days_rejected += 1
        else:
            source.counts.days_missing += 1
        previous_titles = []
        if old and old.status == "stored":
            previous_titles = [r.article for r in c.top(old.payload, PROJECT, day).articles]
        path = f"bronze/{'rejected' if result == 'rejected' else 'top_day'}/{day}.json.gz"
        records[day] = Day(
            date=day,
            status=result,
            http_status=record.status or None,
            attempts=attempt,
            rows=rows,
            object_key=path,
            requested_at=record.requested_at,
            run_id=record.run_id,
            payload=record.body,
            previous_titles=previous_titles,
        )
    if source.counts.top_requests >= PROFILE.backfill_top_cap or (
        source.counts.top_requests - before
        == PROFILE.top_base_per_week + PROFILE.top_retry_per_week
        and any(records[d].status != "stored" for d in dates)
    ):
        source.counts.reason = "budget_exhausted"
