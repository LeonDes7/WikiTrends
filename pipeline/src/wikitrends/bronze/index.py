"""Durable logical key lookup."""

from dataclasses import dataclass
from datetime import datetime

from wikitrends.lake.local import LocalLake
from wikitrends.lake.table import read_table, write_table

SCHEMA = (
    "logical_key varchar,outcome varchar,object_key varchar,line bigint,"
    "run_id varchar,stored_at timestamptz"
)


@dataclass(frozen=True)
class IndexRow:
    source: str
    project: str | None
    logical_key: str
    outcome: str
    object_key: str
    line: int
    run_id: str
    stored_at: datetime


def index_key(source: str, project: str | None) -> str:
    return f"bronze/_index/{source}/project={project or 'global'}.parquet"


class BronzeIndex:
    def __init__(self, lake: LocalLake) -> None:
        self.lake = lake
        self.rows: dict[str, dict[str, IndexRow]] = {}
        self.dirty: set[str] = set()

    def _load(self, source: str, project: str | None) -> dict[str, IndexRow]:
        key = index_key(source, project)
        if key not in self.rows:
            rows: dict[str, IndexRow] = {}
            if self.lake.exists(key):
                for logical, outcome, obj, line, run, ts in read_table(self.lake.path(key)):
                    if not isinstance(ts, datetime) or not isinstance(line, int):
                        raise TypeError("invalid index row")
                    rows[str(logical)] = IndexRow(
                        source, project, str(logical), str(outcome), str(obj), line, str(run), ts
                    )
            self.rows[key] = rows
        return self.rows[key]

    def lookup(self, source: str, project: str | None, logical_key: str) -> IndexRow | None:
        return self._load(source, project).get(logical_key)

    def missing_final(self, source: str, project: str | None, logical_key: str) -> bool:
        row = self._load(source, project).get(logical_key)
        return row is not None and row.outcome == "no_data"

    def has(self, source: str, project: str | None, logical_key: str) -> bool:
        row = self._load(source, project).get(logical_key)
        return row is not None and row.outcome in ("stored", "no_data")

    def update(self, rows: list[IndexRow]) -> None:
        for row in rows:
            if row.outcome == "stored" or (
                row.source == "pageviews_api" and row.outcome == "no_data"
            ):
                previous = self._load(row.source, row.project).get(row.logical_key)
                if previous and (
                    previous.stored_at > row.stored_at
                    or (previous.outcome == "stored" and row.outcome == "no_data")
                ):
                    continue
                self._load(row.source, row.project)[row.logical_key] = row
                self.dirty.add(index_key(row.source, row.project))

    def save(self) -> None:
        for key in sorted(self.dirty):
            write_table(
                self.lake.path(key),
                SCHEMA,
                [
                    (r.logical_key, r.outcome, r.object_key, r.line, r.run_id, r.stored_at)
                    for r in self.rows[key].values()
                ],
            )
            self.dirty.remove(key)
