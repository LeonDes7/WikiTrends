"""Offline public board audit. Requires the project's Node 24 for the exact audience policy.

Run python -m wikitrends.weekly.public_reconcile --snapshot ROOT --public web/dist/data/v2
on a trusted restored snapshot. Inputs are read only. An old archive is valid if its
publication timestamps match the snapshot and are not in the future.
"""

import argparse
import json
import shutil
import subprocess
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path

import duckdb
from pydantic import TypeAdapter

from wikitrends.errors import WikiTrendsError
from wikitrends.lake.local import LocalLake

from .models import Board, Index, Leader
from .rank import HISTORY, LIMIT, History, movement
from .reference import MEAN
from .resolve import Cache
from .settings import ROOT
from .verify import verify

# Only the policy comes from the web implementation. No publicRankings or emitted
# rows feed the analytical reference. Titles are sent via stdin, never as code.
POLICY = """
import {readFileSync} from 'node:fs';
import {exclusion} from './audience.ts';
const rows=JSON.parse(readFileSync(0,'utf8'));
console.log(JSON.stringify(rows.map(args => exclusion(...args) !== null)));
"""


def excluded(rows: list[Leader]) -> list[bool]:
    node = shutil.which("node")
    if not node:
        raise ValueError("Install the project's Node 24 to evaluate audience.ts")
    result = subprocess.run(  # noqa: S603 - fixed local module and script, data via stdin
        [node, "--input-type=module", "-e", POLICY],
        cwd=ROOT / "web/src/lib",
        input=json.dumps([(r.article_id, r.page_id, r.canonical_title) for r in rows]).encode(),
        check=True,
        capture_output=True,
        timeout=30,
    )
    return TypeAdapter(list[bool]).validate_json(result.stdout, strict=True)


def candidates(lake: LocalLake, board: Board, known: Cache) -> list[Leader]:
    start = board.week.week_start
    path = lake.path(f"silver/v2_observations/{start}.parquet")
    with duckdb.connect(config={"threads": 1}) as db:
        db.read_parquet(str(path)).create_view("silver")
        rows = db.execute(
            f"""SELECT title_key, sum(views) AS total, count(*) AS n,
                min(rank_published) AS best, {MEAN} AS average, list(date)
               FROM silver WHERE NOT excluded GROUP BY title_key
               ORDER BY total DESC,n DESC,best,average,title_key"""  # noqa: S608 - fixed reference MEAN
        ).fetchall()
    results = []
    for i, (title, total, n, best, avg, dates) in enumerate(rows, 1):
        if not set(dates) <= set(board.week.observed_dates):
            raise ValueError(f"{start}: unexpected Silver date")
        row = Leader(
            week_start=start,
            rank=min(i, LIMIT),
            article_id=title,
            canonical_title=title,
            observed_views=total,
            observed_days=n,
            best_daily_rank=best,
            avg_daily_rank=avg,
        )
        if i <= len(board.records):
            gold = board.records[i - 1]
            if any(
                getattr(gold, k) != getattr(row, k)
                for k in (
                    "article_id",
                    "observed_views",
                    "observed_days",
                    "best_daily_rank",
                    "avg_daily_rank",
                )
            ):
                raise ValueError(f"{start}: Silver/Gold mismatch at rank {i}")
            row.page_id = gold.page_id
            row.canonical_title = gold.canonical_title
            row.resolution_status = gold.resolution_status
            if gold.resolution_status == "resolved" and gold.page_id:
                known[title] = (gold.page_id, gold.canonical_title)
        elif title in known:
            row.page_id, row.canonical_title = known[title]
            row.resolution_status = "resolved"
        results.append(row)
    if len(board.records) != min(LIMIT, len(results)):
        raise ValueError(f"{start}: unexpected Gold cardinality")
    return results


def expected(lake: LocalLake, source: Board, history: History, known: Cache) -> Board:
    pool = candidates(lake, source, known)
    flags = excluded(pool)
    retained = [r for r, blocked in zip(pool, flags, strict=True) if not blocked]
    rows = retained[:LIMIT]
    resolved: Cache = {}
    for rank, row in enumerate(rows, 1):
        row.rank = rank
        if row.page_id is not None:
            resolved[row.article_id] = (row.page_id, row.canonical_title)
    week = source.week.model_copy(
        update={"leaderboard_count": len(rows), "left_censored": len(history) < HISTORY}
    )
    return Board(week=week, records=movement(rows, history, resolved))


def check_board(actual: Board, want: Board) -> None:
    week = want.week
    if actual.week != week or len(actual.records) != len(want.records):
        raise ValueError(f"{week.week_start}: metadata or row count mismatch")
    if sum(r.observed_views for r in actual.records) != sum(r.observed_views for r in want.records):
        raise ValueError(f"{week.week_start}: observed_views sum mismatch")
    for row, target in zip(actual.records, want.records, strict=True):
        # The web client appends shared_page last. Flag order carries no meaning.
        for field in Leader.model_fields:
            a, b = getattr(row, field), getattr(target, field)
            if field == "flags":
                a, b = sorted(a), sorted(b)
            if a != b:
                raise ValueError(f"{week.week_start}: rank {target.rank} {field} mismatch")


def reconcile(snapshot: Path, public: Path) -> dict[str, int]:
    lake = LocalLake(snapshot)
    index, boards = verify(lake)
    live = Index.model_validate_json((public / "meta/weeks.json").read_bytes(), strict=True)
    if (
        not boards
        or live != index
        or live.latest_week != max(boards)
        or (live.window_start != min(boards) or live.window_end != max(boards) + timedelta(days=6))
    ):
        raise ValueError("Invalid publication index or window")
    files = {e.file for e in live.weeks}
    actual = {p.relative_to(public).as_posix() for p in (public / "weeks").rglob("*.json")}
    if files != actual or len(files) != len(live.weeks):
        raise ValueError("Missing, duplicate or orphan board files")
    history: History = {}
    known: Cache = {}
    replacements = 0
    for entry in sorted(live.weeks, key=lambda e: e.week_start):
        start = entry.week_start
        if entry.file != f"weeks/{start}-r{entry.revision}.json":
            raise ValueError(f"{start}: unexpected filename")
        source = boards[start]
        stamp = source.week.published_at
        if not stamp or not stamp.tzinfo or stamp > datetime.now(UTC):
            raise ValueError(f"{start}: invalid publication timestamp")
        want = expected(lake, source, history, known)
        board = Board.model_validate_json((public / entry.file).read_bytes(), strict=True)
        check_board(board, want)
        history[start] = want
        replacements += len(
            {r.article_id for r in want.records} - {r.article_id for r in source.records}
        )
    return {
        "weeks": len(history),
        "rows": sum(len(b.records) for b in history.values()),
        "replacements": replacements,
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", required=True, type=Path)
    parser.add_argument("--public", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        print(json.dumps(reconcile(args.snapshot, args.public)))
    except (OSError, ValueError, WikiTrendsError, duckdb.Error, subprocess.SubprocessError) as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
