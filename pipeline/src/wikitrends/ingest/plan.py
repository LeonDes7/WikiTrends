"""Plan dates using all previous outcomes rather than a high watermark."""

from collections.abc import Iterable
from datetime import date, datetime, timedelta
from itertools import islice
from pathlib import Path

import yaml

from wikitrends.errors import ConfigError
from wikitrends.lake.local import LocalLake
from wikitrends.lake.table import read_table, write_table
from wikitrends.sources.contracts import check_day

type DayRow = tuple[str, datetime, str, date, str, str]


def history(lake: LocalLake, project: str) -> dict[date, str]:
    state: dict[date, tuple[datetime, str]] = {}
    for key in lake.iter_keys("ops/ingest_days/"):
        for _, ts, p, day, _, status in read_table(lake.path(key)):
            if (
                p == project
                and isinstance(day, date)
                and isinstance(ts, datetime)
                and (day not in state or ts > state[day][0])
            ):
                state[day] = (ts, str(status))
    return {k: v[1] for k, v in state.items()}


def save_days(lake: LocalLake, run: str, rows: list[DayRow]) -> None:
    write_table(
        lake.path(f"ops/ingest_days/run={run}.parquet"),
        "run_id varchar, ts timestamptz, project varchar,date date,source varchar,status varchar",
        rows,
    )


def dates(start: date, end: date) -> Iterable[date]:
    return (start + timedelta(days=i) for i in range((end - start).days + 1))


def target_dates(previous: dict[date, str], latest: date, cap: int = 14) -> list[date]:
    start = min(previous, default=latest)
    return list(islice((d for d in dates(start, latest) if previous.get(d) != "ingested"), cap))


def work(source: str, topics: Iterable[str], start: date, end: date) -> list[str]:
    if check_day(start) > check_day(end):
        raise ConfigError("inverted backfill dates")
    return [d.isoformat() for d in dates(start, end)] if source == "top" else sorted(set(topics))


def topic_file(path: Path) -> set[str]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if isinstance(data, dict):
        data = data.get("titles", data.get("topics", data.get("add", [])))
    if not isinstance(data, list):
        raise ConfigError("expected a YAML title list")
    return {str(x["title"] if isinstance(x, dict) else x).replace(" ", "_") for x in data}
