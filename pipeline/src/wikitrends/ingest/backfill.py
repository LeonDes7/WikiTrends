"""Shared checkpoint state and resumable backfill."""

import time
from collections.abc import Callable
from datetime import date
from itertools import batched

from wikitrends.bronze.writer import BronzeWriter
from wikitrends.config import Settings
from wikitrends.errors import StorageError, UpstreamError
from wikitrends.http import BudgetExhaustedError, WikimediaClient
from wikitrends.ingest.plan import DayRow, save_days, work
from wikitrends.lake.local import LocalLake
from wikitrends.lake.table import read_table, write_table
from wikitrends.ops.dq_results import DqResult, write_results
from wikitrends.ops.gap_ledger import GapLedger
from wikitrends.ops.request_log import write_requests
from wikitrends.sources.mediawiki import Metadata, digest
from wikitrends.sources.pageviews_api import fetch_history
from wikitrends.sources.top_api import fetch_day

MAX_BEFORE_METRICS = 199


class Session:
    def __init__(
        self,
        settings: Settings,
        client: WikimediaClient,
        publish: Callable[[set[str]], None],
        *,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.settings = settings
        self.cfg = settings.ingest
        self.client = client
        self.run = client.run_id
        self.clock = clock
        self.last = self.started = clock()
        self.publish = publish
        self.lake = LocalLake(settings.lake_root)
        self.initial = set(self.lake.iter_keys())
        self.writer = BronzeWriter(self.lake, self.run, self.cfg)
        self.meta = Metadata(client, self.writer)
        self.gaps = GapLedger(self.run, self.lake)
        self.days: list[DayRow] = []
        self.results: list[DqResult] = []
        self.deleted: set[str] = set()
        self.summary: dict[str, int] = dict.fromkeys(
            ("requested", "stored", "no_data", "failed", "remaining"), 0
        )
        self.status = "success"
        self.seen: set[str] = set()
        for key in self.lake.iter_keys("ops/seen_titles/"):
            self.seen.update(str(row[1]) for row in read_table(self.lake.path(key)))
        self.new_titles: set[str] = set()
        self.refresh_left = 500

    def flush(self) -> None:
        self.writer.flush()
        if self.new_titles:
            write_table(
                self.lake.path(f"ops/seen_titles/run={self.run}.parquet"),
                "run_id varchar,title varchar",
                [(self.run, t) for t in sorted(self.new_titles)],
            )
        self.gaps.save(self.lake)
        write_requests(self.lake, self.run, self.client.request_log)
        write_results(self.lake, self.run, self.results)
        save_days(self.lake, self.run, self.days)
        if len(set(self.lake.iter_keys()) - self.initial) > MAX_BEFORE_METRICS:
            raise StorageError("checkpoint exceeds run file budget")
        for state in ("open", "persistent"):
            self.summary[state] = sum(s.status == state for s in self.gaps.state().values())

    def tick(self) -> None:
        now = self.clock()
        if now - self.started >= 60 * self.cfg.max_runtime_minutes:
            raise BudgetExhaustedError("runtime limit")
        if now - self.last >= 60 * self.cfg.checkpoint_minutes:
            self.flush()
            self.publish(self.deleted)
            self.last = now


def backfill(
    session: Session,
    source: str,
    project: str,
    topics: set[str],
    *,
    start: date,
    end: date,
    refresh: bool = False,
) -> None:
    items = work(source, topics, start, end)
    session.summary["remaining"] = len(items)
    for chunk in batched(items, session.cfg.batch_max_records):
        for item in chunk:
            session.tick()
            try:
                outcome = unit(
                    session, source, project, item, start=start, end=end, refresh=refresh
                )
            except UpstreamError:
                outcome = "failed"
            if outcome:
                session.summary["requested"] += 1
                session.summary[outcome if outcome in ("stored", "no_data") else "failed"] += 1
            session.summary["remaining"] -= 1


def unit(
    s: Session, source: str, p: str, item: str, *, start: date, end: date, refresh: bool
) -> str | None:
    agent = s.cfg.agent
    keys = {
        "top": f"top_api|{p}|all-access|{item}",
        "per_article": f"pageviews_api|{p}|{agent}|{item}|{start:%Y%m%d}|{end:%Y%m%d}",
        "metadata": f"mediawiki|{p}|resolve|{digest([item])}",
    }
    key = keys[source]
    if not refresh and s.writer.index.has(key.split("|")[0], p, key):
        return None
    if source == "metadata":
        s.meta.resolve(p, [item])
        return "stored"
    if source == "top":
        return fetch_day(
            s.client, s.writer, s.gaps, p, date.fromisoformat(item), refresh=refresh
        ).outcome
    return fetch_history(
        s.client, s.writer, p, item, start=start, end=end, agent=agent, refresh=refresh
    ).outcome
