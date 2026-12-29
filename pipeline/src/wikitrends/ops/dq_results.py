"""Append one ingestion quality table per run."""

import datetime as dt
from dataclasses import astuple, dataclass

from wikitrends.lake.local import LocalLake
from wikitrends.lake.table import write_table

SCHEMA = """run_id varchar,ts timestamptz,"check" varchar,project varchar,date date,
subject varchar,severity varchar,passed boolean,observed double,threshold double,details varchar"""


@dataclass(frozen=True)
class DqResult:
    run_id: str
    ts: dt.datetime
    check: str
    project: str
    date: dt.date
    subject: str
    severity: str
    passed: bool
    observed: float | None
    threshold: float | None
    details: str


def write_results(lake: LocalLake, run_id: str, rows: list[DqResult]) -> str:
    key = f"ops/dq_results/run={run_id}.parquet"
    if any(r.run_id != run_id for r in rows):
        raise ValueError("mixed run identifiers")
    write_table(lake.path(key), SCHEMA, [astuple(r) for r in rows])
    return key
