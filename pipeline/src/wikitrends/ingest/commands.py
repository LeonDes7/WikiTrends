"""CLI integration. The live client requires explicit opt-in and a working contact."""

import os
from collections.abc import Callable
from datetime import date, timedelta
from pathlib import Path

from wikitrends.config import Settings, SnapshotBackendKind
from wikitrends.errors import BudgetExhaustedError, ConfigError, DataQualityError
from wikitrends.http import WikimediaClient
from wikitrends.ingest.backfill import Session, backfill
from wikitrends.ingest.compact import compact, expired, month_for
from wikitrends.ingest.daily import daily
from wikitrends.ingest.plan import topic_file
from wikitrends.ingest.seeding import seed, tracked
from wikitrends.lake.local import LocalLake
from wikitrends.ops.metrics import RunRecorder
from wikitrends.runctx import git_sha, utcnow
from wikitrends.snapshots import build_store
from wikitrends.snapshots.store import SnapshotStore


def restore(
    settings: Settings,
    store: SnapshotStore,
    lake: LocalLake,
    *,
    daily_run: bool,
    seed_run: bool = False,
    include_bronze_api: bool = False,
) -> set[str]:
    latest = store.latest_valid()
    if not latest:
        return set()
    today = utcnow().date()
    keep = settings.ingest.bronze_dump_retention_days
    deleted = set()
    prefixes = {"state/", "ops/", "bronze/_index/", "bronze/seeds/"}
    if include_bronze_api:
        prefixes.add("bronze/pageviews_api/")
    if seed_run:
        prefixes.add("bronze/top_api/")
    for entry in store.read_manifest(latest).files:
        key = entry.path
        if daily_run and expired(key, today, keep):
            deleted.add(key)
            continue
        if key.startswith("bronze/dump_daily/") and not expired(key, today, keep):
            prefixes.add(key)
        if daily_run and key.startswith("bronze/") and "/batch=" in key:
            month = month_for(key)
            if month and month < today.strftime("%Y-%m"):
                prefixes.update([key, key.rsplit("/", 1)[0] + "/month=" + month + ".ndjson.gz"])
    store.restore(lake, snapshot_id=latest.snapshot_id, prefixes=sorted(prefixes))
    return deleted


def execute(
    s: Session,
    command: str,
    project: str,
    *,
    source: str,
    topics: Path | None,
    start: date,
    end: date,
    refresh: bool,
    final: bool,
) -> None:
    if command == "daily":
        daily(s, project, final=final)
        if s.days:
            s.deleted.update(compact(s.lake, utcnow().date(), s.cfg.bronze_dump_retention_days))
    elif command == "seed":
        candidates = seed(s.meta, project, s.settings.resolve_path(Path("config")), s.cfg)
        s.summary["candidates"] = len(candidates)
    else:
        titles = (
            topic_file(topics)
            if topics
            else tracked(s.lake, project, include_material=s.cfg.use_dumps)
        )
        if source != "top" and not titles:
            raise ConfigError("provide topics or seed the project first")
        backfill(s, source, project, titles, start=start, end=end, refresh=refresh)


def fail_run() -> None:
    raise DataQualityError("one or more ingestion units failed")


def run(
    settings: Settings,
    run_id: str,
    command: str,
    emit: Callable[[object], None],
    *,
    project: str | None = None,
    source: str = "top",
    topics: Path | None = None,
    start: date | None = None,
    end: date | None = None,
    refresh: bool = False,
    final: bool = False,
    budget: int | None = None,
    client: WikimediaClient | None = None,
    unified: bool = False,
) -> set[str]:
    end = end or utcnow().date() - timedelta(days=1)
    start = start or end - timedelta(days=settings.ingest.history_days - 1)
    project = project or settings.ingest.projects[0]
    if project not in settings.ingest.projects:
        raise ConfigError("unknown project")
    if client is None:
        if os.getenv("WIKITRENDS_LIVE") != "1" or not os.getenv("WIKITRENDS_USER_AGENT__CONTACT"):
            raise ConfigError("live requests require opt-in and a working User-Agent contact")
        client = WikimediaClient(
            settings, budget=budget if budget is not None else settings.ingest.daily_request_budget
        )
    client.run_id = run_id
    lake = LocalLake(settings.lake_root)
    store = build_store(settings)
    sha = git_sha()

    def publish(deleted: set[str]) -> None:
        if unified:
            return
        store.publish(
            lake, run_id=run_id, git_sha=sha, carry_forward=True, delete_paths=sorted(deleted)
        )

    with client:
        deleted = (
            restore(
                settings,
                store,
                lake,
                daily_run=command == "daily",
                seed_run=command == "seed",
                include_bronze_api=unified,
            )
            if settings.snapshots.backend == SnapshotBackendKind.GITHUB_RELEASE
            else set()
        )
        session = Session(settings, client, publish)
        session.deleted.update(deleted)
        try:
            with RunRecorder(lake, run_id, command, sha):
                try:
                    execute(
                        session,
                        command,
                        project,
                        source=source,
                        topics=topics,
                        start=start,
                        end=end,
                        refresh=refresh,
                        final=final,
                    )
                except BudgetExhaustedError:
                    session.status = "budget_exhausted"
                    session.flush()
                    raise
                session.flush()
                if session.summary["failed"]:
                    session.status = "failed"
                    fail_run()
        except BudgetExhaustedError:
            pass
        except DataQualityError:
            if session.status != "failed":
                raise
        if (
            command != "daily"
            or session.days
            or session.status == "budget_exhausted"
            or session.gaps.pending
        ):
            publish(session.deleted)
        repairs = [
            [k.dataset, k.project, k.date.isoformat()]
            for k, v in sorted(session.gaps.state().items())
            if v.status == "persistent"
        ]
        emit(
            {
                "persistent_gaps": repairs,
                "status": session.status,
                "run_id": run_id,
                "days": session.days,
                **session.summary,
            }
        )
        if session.status == "failed":
            raise DataQualityError("date failures recorded")
        if unified and (
            session.status != "success"
            or not any(row[-1] in ("ingested", "fallback") for row in session.days)
        ):
            raise DataQualityError("daily ingestion did not complete a date")
        return session.deleted
