"""Event-sourced top-list retries. An opening 404 is failed attempt one."""

import datetime as dt
from collections.abc import Iterable
from dataclasses import astuple, dataclass
from typing import Literal, NamedTuple

from pydantic import TypeAdapter

from wikitrends.lake.local import LocalLake
from wikitrends.lake.table import read_table, write_table

SCHEMA = """run_id varchar,ts timestamptz,dataset varchar,project varchar,date date,
event varchar,attempt integer,next_retry_at timestamptz"""
HOURS = (1, 6, 24, 72, 168)


class GapKey(NamedTuple):
    dataset: str
    project: str
    date: dt.date


@dataclass(frozen=True)
class GapEvent:
    run_id: str
    ts: dt.datetime
    dataset: str
    project: str
    date: dt.date
    event: Literal["gap_opened", "gap_attempt", "gap_closed"]
    attempt: int
    next_retry_at: dt.datetime | None


@dataclass(frozen=True)
class GapState:
    status: str
    attempt: int
    next_retry_at: dt.datetime | None


def fold(events: Iterable[GapEvent]) -> dict[GapKey, GapState]:
    states: dict[GapKey, GapState] = {}
    for e in events:
        status = "persistent" if e.attempt >= len(HOURS) else "open"
        states[GapKey(e.dataset, e.project, e.date)] = GapState(
            "closed" if e.event == "gap_closed" else status, e.attempt, e.next_retry_at
        )
    return states


class GapLedger:
    def __init__(self, run_id: str, lake: LocalLake | None = None) -> None:
        self.run_id = run_id
        self.events: list[GapEvent] = []
        self.pending: list[GapEvent] = []
        if lake:
            adapter = TypeAdapter(GapEvent)
            for path in lake.iter_keys("ops/gap_events/"):
                if path.endswith(".parquet"):
                    for row in read_table(lake.path(path)):
                        event = adapter.validate_python(
                            dict(zip(GapEvent.__annotations__, row, strict=True))
                        )
                        self.events.append(event)
                        if event.run_id == run_id:
                            self.pending.append(event)
            self.events.sort(key=lambda e: e.ts)
        self._states = fold(self.events)

    def append(self, event: GapEvent) -> None:
        if event.run_id != self.run_id:
            raise ValueError("mixed run identifiers")
        self.events.append(event)
        self.pending.append(event)
        self._states.update(fold([event]))

    def record(self, key: GapKey, now: dt.datetime, *, success: bool) -> None:
        previous = self._states.get(key)
        count = previous.attempt if previous and previous.status != "closed" else 0
        if success and not count:
            return
        attempt = 0 if success else count + 1
        retry = None if success else now + dt.timedelta(hours=HOURS[min(count, len(HOURS) - 1)])
        self.append(
            GapEvent(
                self.run_id,
                now,
                *key,
                "gap_closed" if success else ("gap_attempt" if count else "gap_opened"),
                attempt,
                retry,
            )
        )

    def state(self) -> dict[GapKey, GapState]:
        return self._states.copy()

    def due(self, now: dt.datetime, limit: int) -> list[GapKey]:
        due = sorted(
            (s.next_retry_at, k)
            for k, s in self._states.items()
            if s.attempt <= len(HOURS) and s.next_retry_at is not None and s.next_retry_at <= now
        )
        return [k for _, k in due[: max(0, limit)]]

    def save(self, lake: LocalLake) -> str:
        key = f"ops/gap_events/run={self.run_id}.parquet"
        write_table(lake.path(key), SCHEMA, [astuple(e) for e in self.pending])
        return key
