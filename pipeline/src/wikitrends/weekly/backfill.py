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
        index, self.history = verify(self.lake)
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
        )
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
            collect(source, start, self.records, refresh=refresh)
        records = [self.records[d] for d in dates if d in self.records]
        observed = [r.date for r in records if r.status == "stored"]
        state = status(start, set(observed), self.now)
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
            self.withheld.add(start)
        if command != "collect" and state in {"complete", "incomplete"}:
            rows = rank(start, observations)
            week.leaderboard_count = len(rows)
            board = Board(week=week, records=rows)
            gate(board, self.records, observations)
            resolve(source, [r.article_id for r in rows], self.cache)
            board.records = movement(rows, self.history, self.cache)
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
        collect(source, start, self.records, mode="repair")
        if not all(self.records[d].status == "stored" for d in days(start)):
            print(f"Still incomplete: {start}; keeping published revision")
            return
        self.week(source, start, "publish", refresh=False, revise=True)
        print(f"Repaired {start} as revision {self.history[start].week.revision}")

    def metrics(self) -> None:
        values = {
            **asdict(self.counts),
            "run_id": self.run_id,
            "git_sha": self.sha,
            "snapshot_id": self.snapshot_id,
            "duration_s": self.clock() - self.started,
            "peak_memory_bytes": max(self.peak, self.process.memory_info().rss),
        }
        atomic_write_bytes(
            self.root / "ops" / "runs" / f"{self.run_id}.json", json.dumps(values).encode()
        )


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
        except DataQualityError:
            session.counts.reason = "gate_failed"
            raise
        except Exception:
            session.counts.reason = "failed"
            raise
        finally:
            session.metrics()
        return session.counts
