"""Stable weekly partitions. All SQL identifiers and types below are internal constants."""

from collections.abc import Sequence
from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb
from pydantic import BaseModel

SILVER = {
    "date": "DATE",
    "title_key": "VARCHAR",
    "rank_published": "INTEGER",
    "views": "BIGINT",
    "excluded": "BOOLEAN",
    "exclusion_reason": "VARCHAR",
    "duplicate_resolved": "BOOLEAN",
    "source_run_id": "VARCHAR",
}
GOLD = {
    "week_start": "DATE",
    "rank": "INTEGER",
    "article_id": "VARCHAR",
    "page_id": "BIGINT",
    "canonical_title": "VARCHAR",
    "resolution_status": "VARCHAR",
    "observed_views": "BIGINT",
    "observed_days": "INTEGER",
    "best_daily_rank": "INTEGER",
    "avg_daily_rank": "DOUBLE",
    "previous_rank": "INTEGER",
    "rank_delta": "INTEGER",
    "movement": "VARCHAR",
    "streak_weeks": "INTEGER",
    "streak_censored": "BOOLEAN",
    "flags": "VARCHAR[]",
}


def write_partition(path: Path, rows: Sequence[BaseModel], *, gold: bool) -> None:
    columns = GOLD if gold else SILVER
    order = "rank" if gold else "date, title_key"
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=path.parent) as tmp:
        target = Path(tmp) / "partition.parquet"
        with duckdb.connect(config={"threads": 1}) as db:
            fields = ", ".join(f'"{name}" {kind}' for name, kind in columns.items())
            db.execute("CREATE TABLE records (" + fields + ")")
            if rows:
                arrays = [[getattr(row, name) for row in rows] for name in columns]
                params = ", ".join("unnest(?)" for _ in columns)
                db.execute("INSERT INTO records SELECT " + params, arrays)
            db.execute(
                "COPY (SELECT * FROM records ORDER BY "  # noqa: S608 - fixed partition order only
                + order
                + ") TO ? (FORMAT PARQUET, COMPRESSION ZSTD, ROW_GROUP_SIZE 8192)",
                [str(target)],
            )
        target.replace(path)
