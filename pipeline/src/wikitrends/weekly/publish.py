"""Stage exports inside a disposable lake. A valid snapshot is the commit point."""

import gzip
from collections.abc import Callable
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

from pydantic import TypeAdapter, ValidationError

from wikitrends.errors import DataQualityError
from wikitrends.lake.local import LocalLake, atomic_write_bytes
from wikitrends.snapshots.local_backend import LocalSnapshotBackend
from wikitrends.snapshots.store import SnapshotStore

from .clean import Observation
from .collect import Day
from .models import Board, Entry, Index, Week
from .parquet import write_partition
from .plan import WEEK, days
from .rank import History
from .settings import PROFILE
from .telemetry import LEDGER, LedgerEntry, Telemetry
from .verify import verify


def gate(board: Board, records: dict[date, Day], observations: list[Observation]) -> None:
    try:
        Board.model_validate(board)
    except ValidationError as exc:
        raise DataQualityError("Invalid weekly contract") from exc
    week = board.week
    if week.week_start.weekday():
        raise DataQualityError("Week must start on Monday")
    dates = days(week.week_start)
    observed = [d for d in dates if d in records and records[d].status == "stored"]
    missing = sorted(set(dates) - set(observed))
    if (
        observed != week.observed_dates
        or missing != week.missing_dates
        or week.week_end != dates[-1]
        or len(observed) < PROFILE.min_days_to_publish
        or week.status != ("incomplete" if missing else "complete")
    ):
        raise DataQualityError("Invalid weekly coverage")
    if not missing and any((records[d].rows or 0) < PROFILE.min_articles_per_day for d in dates):
        raise DataQualityError("volume_anomaly")
    if any(r.date not in observed or r.views < 0 for r in observations):
        raise DataQualityError("Observation outside stored dates")
    if len({(r.date, r.title_key) for r in observations}) != len(observations):
        raise DataQualityError("Duplicate observation")
    if len({r.article_id for r in board.records}) != len(
        board.records
    ) or week.leaderboard_count != len(board.records):
        raise DataQualityError("Invalid article cardinality")
    for i, row in enumerate(board.records, 1):
        if row.rank != i or row.week_start != week.week_start or row.observed_days > len(observed):
            raise DataQualityError("Invalid weekly rank or coverage")


def expired(keys: set[date], limit: int) -> set[date]:
    if not keys:
        return set()
    return {d for d in keys if d <= max(keys) - limit * WEEK}


def pack(path: Path, content: bytes) -> None:
    atomic_write_bytes(path, gzip.compress(content, compresslevel=1, mtime=0))


def write_layers(
    lake: LocalLake, week: Week, observations: list[Observation], board: Board | None
) -> None:
    """Finish both representations before the next checkpoint can publish them."""
    silver = f"silver/v2_observations/{week.week_start}"
    gold = f"gold/v2_weeks/{week.week_start}"
    pack(lake.path(silver + ".json.gz"), TypeAdapter(list[Observation]).dump_json(observations))
    write_partition(lake.path(silver + ".parquet"), observations, gold=False)
    lake.write_bytes(gold + ".json", week.model_dump_json().encode())
    if board is not None:
        write_partition(lake.path(gold + ".parquet"), board.records, gold=True)


def checkpoint(
    store: SnapshotStore,
    root: Path,
    lake: LocalLake,
    history: History,
    *,
    withheld: set[date],
    run_id: str,
    sha: str,
    remove: set[str],
    telemetry: Telemetry,
    deadline: bool,
    entry: Callable[[], LedgerEntry] | None,
) -> int:
    if store.tag_prefix != PROFILE.tag_prefix:
        raise ValueError("V2 store required")
    entries = []
    for start, board in sorted(history.items()):
        name = f"weeks/{start}-r{board.week.revision}.json"
        entries.append(
            Entry(
                week_start=start, status=board.week.status, revision=board.week.revision, file=name
            )
        )
        lake.write_bytes("export/" + name, board.model_dump_json().encode())
    latest = max(history, default=None)
    index = Index(
        window_start=min(history, default=None),
        window_end=days(latest)[-1] if latest else None,
        latest_week=latest,
        withheld_weeks=sorted(withheld),
        weeks=entries,
    )
    lake.write_bytes("export/meta/weeks.json", index.model_dump_json().encode())
    keep = {"export/" + e.file for e in entries}
    remove.update(set(lake.iter_keys("export/weeks/")) - keep)
    # Supply only retained keys. A failed commit must never discard the previous lake.
    retained = set(lake.iter_keys("")) - remove
    with TemporaryDirectory(dir=root) as tmp:
        staging = LocalLake(Path(tmp))
        # The store carries the prior ledger forward if reporting fails or is idle.
        for key in retained - {LEDGER}:
            staging.write_file(key, lake.path(key))
        # Verify the exact retained set before a remote checkpoint becomes visible.
        if not isinstance(store.backend, LocalSnapshotBackend):
            with telemetry.stage("quality", "staging_verify"):
                verify(staging)
        if entry is not None:
            telemetry.stage_ledger(lake, staging, entry)
        with telemetry.stage("publish", "snapshot_integrity"):
            result = store.publish(
                staging,
                run_id=run_id,
                git_sha=sha,
                force=deadline,  # Preserve mandatory final timeout recovery points.
                carry_forward=True,
                delete_paths=remove,
            )
        if result.created:
            with telemetry.optional("reuse_unavailable"):
                telemetry.published(result, staging)
        target = root / "exports" / result.snapshot_id
        target.parent.mkdir(exist_ok=True)
        if result.created or not target.exists():
            (Path(tmp) / "export").rename(target)
        atomic_write_bytes(root / "latest", result.snapshot_id.encode())
    for key in remove:
        lake.path(key).unlink(missing_ok=True)
    return result.bytes_uploaded
