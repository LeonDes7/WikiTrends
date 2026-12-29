"""Read-only checks on the restored V2 snapshot, before the session uses its history."""

import gzip
import json
import zlib
from datetime import date
from typing import get_args

import duckdb

from wikitrends.errors import DataQualityError, StorageError
from wikitrends.lake.local import LocalLake

from .models import Board, Index, Leader, Week
from .parquet import GOLD, SILVER
from .plan import days

MOVEMENTS = get_args(Leader.model_fields["movement"].annotation)
MAX_DAYS = 7
type Row = dict[str, object]


def check(ok: bool, rule: str, start: date) -> None:
    if not ok:
        raise DataQualityError(f"{rule} failed for {start}")


def read(
    db: duckdb.DuckDBPyConnection, lake: LocalLake, key: str, columns: dict[str, str]
) -> list[Row]:
    table = db.read_parquet(str(lake.path(key)), hive_partitioning=False)
    if table.columns != list(columns) or list(map(str, table.types)) != list(columns.values()):
        raise DataQualityError(f"Wrong Parquet schema for {key}")
    return [dict(zip(columns, row, strict=True)) for row in table.fetchall()]


def silver_check(db: duckdb.DuckDBPyConnection, lake: LocalLake, start: date) -> None:
    prefix = f"silver/v2_observations/{start}"
    rows = read(db, lake, prefix + ".parquet", SILVER)
    keys = [(r["date"], r["title_key"]) for r in rows]
    check(len(set(keys)) == len(rows), "S1", start)
    valid = days(start)
    check(
        all(r["date"] in valid and isinstance(r["views"], int) and r["views"] >= 0 for r in rows),
        "S2",
        start,
    )
    check(all(r["excluded"] or r["exclusion_reason"] is None for r in rows), "S3", start)
    expected = json.loads(gzip.decompress(lake.read_bytes(prefix + ".json.gz")))
    expected.sort(key=lambda r: (r["date"], r["title_key"]))
    for row in expected:
        row["date"] = date.fromisoformat(row["date"])
        check(row.pop("schema_version") == 1, "Silver version", start)
    check(rows == expected, "Silver JSON equivalence", start)


def gold_check(db: duckdb.DuckDBPyConnection, lake: LocalLake, start: date, board: Board) -> None:
    prefix = f"gold/v2_weeks/{start}"
    rows = read(db, lake, prefix + ".parquet", GOLD)
    check(
        all(r["week_start"] == start for r in rows)
        and len({r["article_id"] for r in rows}) == len(rows),
        "G1",
        start,
    )
    check(all(r["rank"] == i for i, r in enumerate(rows, 1)), "G2", start)
    check(
        all(
            isinstance(r["observed_days"], int)
            and 1 <= r["observed_days"] <= MAX_DAYS
            and r["movement"] in MOVEMENTS
            for r in rows
        ),
        "G3",
        start,
    )
    week = Week.model_validate_json(lake.read_bytes(prefix + ".json"))
    check(week.leaderboard_count == len(rows), "G4", start)
    check(
        week == board.week
        and rows == [r.model_dump(exclude={"schema_version"}) for r in board.records],
        "Gold JSON equivalence",
        start,
    )


def verify(lake: LocalLake) -> tuple[Index, dict[date, Board]]:
    try:
        index = Index.model_validate_json(lake.read_bytes("export/meta/weeks.json"))
        history: dict[date, Board] = {}
        for entry in index.weeks:
            start = entry.week_start
            board = Board.model_validate_json(lake.read_bytes("export/" + entry.file))
            check(
                start not in history
                and board.week.week_start == start
                and board.week.revision == entry.revision
                and board.week.status == entry.status,
                "Week index",
                start,
            )
            history[start] = board
        silver = set(history)
        for key in lake.iter_keys("silver/v2_observations/"):
            silver.add(date.fromisoformat(key.split("/")[-1].split(".")[0]))
        expected = {f"gold/v2_weeks/{d}.parquet" for d in history}
        actual = {k for k in lake.iter_keys("gold/v2_weeks/") if k.endswith(".parquet")}
        if expected != actual:
            raise DataQualityError("Gold partition set differs from index")
        with duckdb.connect(config={"threads": 1}) as db:
            for start in sorted(silver):
                silver_check(db, lake, start)
            for start, board in history.items():
                gold_check(db, lake, start, board)
    except (
        StorageError,
        zlib.error,
        OSError,
        EOFError,
        ValueError,
        TypeError,
        KeyError,
        AttributeError,
        duckdb.Error,
    ) as exc:
        raise DataQualityError(f"Invalid restored weekly layers: {exc}") from exc
    return index, history
