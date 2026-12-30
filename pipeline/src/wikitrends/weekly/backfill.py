"""Recoverable V2 sessions. Only snapshot-backed files survive a restart."""

import gzip
import json
import time
from collections.abc import Callable
from dataclasses import asdict
from datetime import UTC, date, datetime
from pathlib import Path
from tempfile import TemporaryDirectory

import httpx
import psutil

from wikitrends.bronze.writer import BronzeWriter
from wikitrends.config import HttpSettings, load_settings
from wikitrends.errors import ConfigError, DataQualityError, IntegrityError
from wikitrends.http import WikimediaClient
from wikitrends.http.cache import ResponseCache
from wikitrends.lake.local import LocalLake, atomic_write_bytes
from wikitrends.ops.gap_ledger import GapLedger
from wikitrends.runctx import git_sha, new_run_id, utcnow
from wikitrends.snapshots.store import SnapshotStore

from .clean import clean
from .collect import Counts, Day, Source, collect
from .models import Board, Week
from .plan import WEEK, days, monday, status, window
from .publish import checkpoint, expired, gate, pack, write_layers
from .rank import HISTORY, History, movement, rank
from .resolve import Cache, resolve
from .settings import PROFILE, ROOT, enabled, store
from .telemetry import CHECK_SCOPE, LedgerEntry, Telemetry
from .verify import verify


class DeadlineError(Exception):
    """Checkpoint before the job timeout."""


class Session:
    def __init__(
        self,
        root: Path,
        lake: LocalLake,
        now: datetime,
        clock: Callable[[], float],
        sleep: Callable[[float], None],
    ):
        self.root = root
        self.lake = lake
        self.store = store(root)
        if now.tzinfo is None:
            raise ValueError("Timezone required")
        self.now = now.astimezone(UTC)
        self.clock = clock
        self.sleep = sleep
        self.started = self.last = clock()
        self.run_id = new_run_id()
        self.sha = git_sha(ROOT)
        self.records: dict[date, Day] = {}
        self.history: History = {}
        self.withheld: set[date] = set()
        self.cache: Cache = {}
        self.counts = Counts()
        self.telemetry = Telemetry(clock)
        self.snapshot_id: str | None = None
        self.peak = 0
        self.process = psutil.Process()

    def restore(self) -> None:
        if self.store.latest_valid() is None:
            return
        try:
            self.store.restore(self.lake)
        except IntegrityError as exc:
            raise DataQualityError("Invalid V2 snapshot integrity") from exc
        with self.telemetry.stage("quality", "restore_verify"):
            index, self.history = verify(self.lake)
        self.telemetry.fingerprint(self.lake)
        self.withheld = set(index.withheld_weeks)
        for board in self.history.values():
            self.cache.update(
                {r.article_id: (r.page_id, r.canonical_title) for r in board.records if r.page_id}
            )
        for key in self.lake.iter_keys("bronze/"):
            record = Day.model_validate_json(gzip.decompress(self.lake.read_bytes(key)))
            if (
                record.date not in self.records
                or self.records[record.date].requested_at < record.requested_at
            ):
                self.records[record.date] = record

    def save(self) -> None:
        remove: set[str] = set()
        starts = {monday(d) for d in self.records}
        for start in expired(starts, PROFILE.raw_retention_weeks):
            remove.add(f"silver/v2_observations/{start}.json.gz")
            remove.add(f"silver/v2_observations/{start}.parquet")
            remove.add(f"gold/v2_weeks/{start}.json")
            for d in days(start):
                self.records.pop(d, None)
                remove.update(f"bronze/{folder}/{d}.json.gz" for folder in ("top_day", "rejected"))
        for record in self.records.values():
            if record.run_id == self.run_id and record.object_key:
                pack(self.lake.path(record.object_key), record.model_dump_json().encode())
        for start in expired(set(self.history), PROFILE.window_weeks):
            remove.add(f"gold/v2_weeks/{start}.parquet")
            del self.history[start]
        self.withheld -= expired(self.withheld | set(self.history), PROFILE.window_weeks)
        self.counts.bytes_published += checkpoint(
            self.store,
            self.root,
            self.lake,
            self.history,
            withheld=self.withheld,
            run_id=self.run_id,
            sha=self.sha,
            remove=remove,
            telemetry=self.telemetry,
            deadline=self.counts.reason == "time_limit",
            entry=self.entry
            if self.counts.weeks_published > self.telemetry.committed
            or (self.telemetry.committed and self.counts.reason == "time_limit")
            else None,
        )
        self.telemetry.committed = self.counts.weeks_published
        self.snapshot_id = (self.root / "latest").read_text(encoding="ascii")
        self.last = self.clock()

    def tick(self) -> None:
        self.peak = max(self.peak, self.process.memory_info().rss)
        # Leave time for a final request and atomic snapshot promotion.
        if self.clock() - self.started >= (PROFILE.max_runtime_minutes - 2) * 60:
            raise DeadlineError
        if self.clock() - self.last >= (PROFILE.checkpoint_minutes - 1) * 60:
            self.save()

    def wait(self, delay: float) -> None:
        self.counts.observe_wait(delay)
        while delay > 0:
            self.tick()
            step = min(delay, 15.0)
            self.sleep(step)
            delay -= step
        self.tick()

    def week(
        self, source: Source, start: date, command: str, *, refresh: bool, revise: bool
    ) -> None:
        previous = self.history.get(start)
        if previous and not revise:
            return
        dates = days(start)
        if start < date(2015, 7, 1) or dates[-1] >= self.now.date():
            raise ValueError("Expected a closed UTC week")
        if command in {"collect", "backfill", "weekly"} or refresh:
            with self.telemetry.stage("collect"):
                collect(source, start, self.records, refresh=refresh)
        records = [self.records[d] for d in dates if d in self.records]
        observed = [r.date for r in records if r.status == "stored"]
        state = status(start, set(observed), self.now)
        with self.telemetry.stage("clean_rank"):
            observations = clean(records)
        week = Week(
            week_start=start,
            week_end=dates[-1],
            status=state,
            observed_dates=observed,
            missing_dates=sorted(set(dates) - set(observed)),
            delayed_dates=[r.date for r in records if r.status == "stored" and r.attempts > 1],
            published_at=None,
            revision=previous.week.revision + 1 if previous else 1,
            leaderboard_count=0,
            run_id=self.run_id,
            git_sha=self.sha,
            left_censored=sum(d < start for d in self.history) < HISTORY,
        )
        if state == "withheld" and not previous:
            self.counts.weeks_withheld += int(start not in self.withheld)
            self.withheld.add(start)
        if command != "collect" and state in {"complete", "incomplete"}:
            with self.telemetry.stage("clean_rank"):
                rows = rank(start, observations)
            week.leaderboard_count = len(rows)
            board = Board(week=week, records=rows)
            with self.telemetry.stage("quality", "weekly_gate"):
                gate(board, self.records, observations)
            with self.telemetry.stage("resolve"):
                resolve(source, [r.article_id for r in rows], self.cache)
            with self.telemetry.stage("clean_rank"):
                board.records = movement(rows, self.history, self.cache)
            with self.telemetry.stage("quality", "weekly_gate"):
                gate(board, self.records, observations)
            if command == "rank":
                atomic_write_bytes(
                    self.root / "candidates" / f"{start}.json", board.model_dump_json().encode()
                )
                return
            board.week.published_at = utcnow()
            week = board.week
            self.history[start] = board
            self.withheld.discard(start)
            self.counts.weeks_revised += int(previous is not None)
            with self.telemetry.optional("quality_warning_unavailable"):
                if week.missing_dates:
                    self.telemetry.warn("incomplete_week")
                prior = self.history.get(start - WEEK)
                if prior and len(prior.records) != len(rows):
                    self.telemetry.warn("leaderboard_count_changed")
            self.counts.weeks_published += 1
            self.counts.records_published += len(rows)
        # Do not replace published layers with an unfinished revision.
        if previous is None or week.published_at is not None:
            write_layers(self.lake, week, observations, self.history.get(start))

    def process_weeks(
        self,
        source: Source,
        command: str,
        start: date | None,
        *,
        refresh: bool,
        revise: bool,
        scheduled: bool,
    ) -> None:
        if scheduled:
            if command != "weekly" or start or refresh or revise:
                raise ValueError("Scheduled mode requires an untargeted weekly run")
            self.scheduled(source)
            return
        starts = (
            window(self.now) if command == "backfill" else [start or monday(self.now.date()) - WEEK]
        )
        for first in starts:
            self.tick()
            self.week(source, first, command, refresh=refresh, revise=revise)

    def scheduled(self, source: Source) -> None:
        """Advance one week at a time; never hand Pages a new partial board."""
        target = monday(self.now.date()) - WEEK
        if self.history:
            target = min(target, max(self.history) + WEEK)
        if target not in self.history:
            with self.telemetry.stage("collect"):
                collect(source, target, self.records, mode="scheduled")
            if all(self.records[d].status == "stored" for d in days(target)):
                self.week(source, target, "publish", refresh=False, revise=False)
            else:
                print(f"Waiting for all seven days of {target}; retaining stored days")
        if self.counts.reason == "complete":
            self.repair_one(source)

    def repair_one(self, source: Source) -> None:
        """Rotate by last gap attempt, including failed attempts persisted in bronze."""
        candidates = []
        retained = sorted(self.history)[-PROFILE.window_weeks :]
        for start in retained:
            week = self.history[start].week
            if week.status != "incomplete" or not week.missing_dates:
                continue
            # An absent or undersized published input needs operator investigation.
            if not all(
                d in self.records
                and self.records[d].status == "stored"
                and (self.records[d].rows or 0) >= PROFILE.min_articles_per_day
                for d in days(start)
                if d not in week.missing_dates
            ):
                print(f"Skipping repair of {start}: check published source days")
                continue
            last = max(
                (self.records[d].requested_at for d in week.missing_dates if d in self.records),
                default=datetime.min.replace(tzinfo=UTC),
            )
            candidates.append((last, start))
        if not candidates:
            return
        _, start = min(candidates)
        gaps = self.history[start].week.missing_dates
        print(f"Checking incomplete week {start}: {', '.join(map(str, gaps))}")
        with self.telemetry.stage("collect"):
            collect(source, start, self.records, mode="repair")
        if not all(self.records[d].status == "stored" for d in days(start)):
            print(f"Still incomplete: {start}; keeping published revision")
            return
        self.week(source, start, "publish", refresh=False, revise=True)
        print(f"Repaired {start} as revision {self.history[start].week.revision}")

    def handoff_record(self) -> None:
        if self.counts.weeks_published and self.counts.reason == "complete":
            atomic_write_bytes(
                self.root / "ops/handoff" / f"{self.run_id}.json",
                json.dumps(self.critical()).encode(),
            )

    def critical(self) -> dict[str, object]:
        return {
            "run_id": self.run_id,
            "git_sha": self.sha,
            "snapshot_id": self.snapshot_id,
            "reason": self.counts.reason,
            "weeks_published": self.counts.weeks_published,
        }

    def entry(self) -> LedgerEntry:
        """Snapshot coverage spans retained source weeks, including incomplete ones."""
        expected = {d for start in {monday(d) for d in self.records} for d in days(start)}
        stored = {d for d, r in self.records.items() if r.status == "stored"}
        return LedgerEntry(
            publication_status="published" if self.counts.reason == "complete" else "partial",
            run_id=self.run_id,
            at=self.now,
            weeks_published=self.counts.weeks_published,
            weeks_revised=self.counts.weeks_revised,
            records_published=self.counts.records_published,
            stored_days=len(stored),
            expected_days=len(expected),
            missing_dates=sorted(d.isoformat() for d in expected - stored),
            recovered_dates=sorted(self.counts.recovered_dates),
            weeks_withheld=self.counts.weeks_withheld,
            requests=self.counts.top_requests + self.counts.resolution_requests,
            retries=self.counts.top_retries + self.counts.resolution_retries,
            warnings=self.telemetry.warnings,
            blocking_checks=self.telemetry.checks,
            stage_seconds=dict(self.telemetry.stages),
        )

    def status(self) -> str:
        if self.counts.reason in {"failed", "gate_failed"}:
            return "failed"
        if self.counts.reason != "complete":
            return "partial"
        return "published" if self.telemetry.committed else "no_change"

    def metrics(self) -> None:
        with self.telemetry.stage("telemetry_export"):
            entry = self.entry()
            values = self.report(entry)
            json.dumps(values, allow_nan=False)
        values["stage_seconds"] = dict(self.telemetry.stages)
        atomic_write_bytes(
            self.root / "ops" / "runs" / f"{self.run_id}.json",
            json.dumps(values, allow_nan=False).encode(),
        )

    def report(self, entry: LedgerEntry) -> dict[str, object]:
        values = {
            **asdict(self.counts),
            **self.critical(),
            "schema_version": 1,
            "at": self.now.isoformat(),
            "publication_status": self.status(),
            "committed_weeks": self.telemetry.committed,
            "requests": entry.requests,
            "retries": entry.retries,
            "backoff_note": "One positive pacing wait after a 429 before the next response.",
            "coverage": {
                "expected_days": entry.expected_days,
                "stored_days": entry.stored_days,
                "missing_dates": entry.missing_dates,
            },
            "quality": {
                "check_scope": CHECK_SCOPE,
                "blocking_checks": entry.blocking_checks,
                "warnings": entry.warnings,
            },
            "reuse": self.telemetry.reuse,
            "reuse_note": "Last changed checkpoint. Data matches exclude the ledger."
            if self.telemetry.reuse
            else "No comparable parent checkpoint or reuse unavailable",
            "duration_s": self.clock() - self.started,
            "peak_memory_bytes": max(self.peak, self.process.memory_info().rss),
        }
        return values


def run(
    root: Path,
    command: str,
    *,
    start: date | None = None,
    refresh: bool = False,
    revise: bool = False,
    scheduled: bool = False,
    now: datetime | None = None,
    destination: SnapshotStore | None = None,
    transport: httpx.BaseTransport | None = None,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
) -> Counts:
    if transport is None and not enabled():
        raise ConfigError("v2.enabled is false")
    if command not in {"collect", "rank", "publish", "backfill", "weekly"}:
        raise ValueError("Unknown weekly command")
    if command == "backfill" and (start or refresh or revise):
        raise ValueError("Backfill cannot revise history")
    root.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=root) as tmp:
        session = Session(root, LocalLake(Path(tmp) / "lake"), now or utcnow(), clock, sleep)
        if destination is not None:
            if destination.tag_prefix != PROFILE.tag_prefix:
                raise ConfigError("Only v2lake- destinations are allowed")
            session.store = destination
        try:
            with session.telemetry.stage("restore", "restore_integrity"):
                session.restore()
            settings = load_settings(ROOT / "config/pipeline.yaml").model_copy(
                update={"http": HttpSettings(max_retries=0)}
            )
            with WikimediaClient(
                settings,
                transport=transport,
                clock=clock,
                sleep=session.wait,
                cache=ResponseCache(Path(tmp) / "http"),
            ) as client:
                source = Source(
                    client,
                    BronzeWriter(LocalLake(Path(tmp) / "scratch"), session.run_id, settings.ingest),
                    GapLedger(session.run_id),
                    session.counts,
                    session.tick,
                )
                try:
                    session.process_weeks(
                        source, command, start, refresh=refresh, revise=revise, scheduled=scheduled
                    )
                except DeadlineError:
                    session.counts.reason = "time_limit"
                if command != "rank":
                    session.save()
                    if destination is None:
                        session.store.prune(PROFILE.retention, dry_run=False)
            session.handoff_record()
        except DataQualityError:
            session.counts.reason = "gate_failed"
            raise
        except Exception:
            session.counts.reason = "failed"
            raise
        finally:
            with session.telemetry.optional("telemetry_export_failed"):
                session.metrics()
        return session.counts
