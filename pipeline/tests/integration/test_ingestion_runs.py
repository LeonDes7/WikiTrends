import bz2
from datetime import date, timedelta
from pathlib import Path

import pytest
from pydantic import ValidationError

from tests.fakes.fake_wikimedia import FakeWikimedia
from tests.unit.test_download import downloader
from wikitrends.config import IngestSettings, Settings
from wikitrends.errors import BudgetExhaustedError, ConfigError, DataQualityError
from wikitrends.ingest import commands, decision, plan
from wikitrends.ingest.backfill import Session
from wikitrends.ingest.compact import compact
from wikitrends.lake.local import LocalLake
from wikitrends.lake.table import read_table
from wikitrends.runctx import new_run_id, utcnow
from wikitrends.snapshots import build_store

P = "en.wikipedia"


def test_runs() -> None:
    settings = Settings(ingest=IngestSettings(use_dumps=True))
    fake = FakeWikimedia()
    fake.dump = bz2.compress(b"en.wikipedia X desktop 1000 A1000")
    lake = LocalLake(settings.lake_root)
    day = utcnow().date() - timedelta(days=1)
    run = new_run_id()
    plan.save_days(lake, run, [(run, utcnow(), P, day - timedelta(days=3), "api", "ingested")])
    reports = []
    commands.run(settings, new_run_id(), "daily", reports.append, client=downloader(fake.handle))
    assert len(reports[-1]["days"]) == 3
    assert plan.history(lake, P)[day] == "ingested"
    store = build_store(settings)
    before = store.latest_valid()
    assert before
    commands.run(settings, new_run_id(), "daily", reports.append, client=downloader(fake.handle))
    assert store.latest_valid() == before
    assert not reports[-1]["days"]
    plan.save_days(lake, new_run_id(), [(run, utcnow(), P, day, "api", "fallback")])
    fake.dump = bz2.compress(b"en.wikipedia bad")
    with pytest.raises(DataQualityError):
        commands.run(
            settings, new_run_id(), "daily", reports.append, client=downloader(fake.handle)
        )
    assert plan.history(lake, P)[day] == "failed"
    fake.dump = bz2.compress(b"en.wikipedia X desktop 1000 A1000")
    commands.run(settings, new_run_id(), "daily", reports.append, client=downloader(fake.handle))
    assert plan.history(lake, P)[day] == "ingested"


def test_budget_and_resume(tmp_path: Path) -> None:
    settings = Settings()
    fake = FakeWikimedia()
    reports = []
    path = tmp_path / "titles.yaml"
    path.write_text("titles: [A,B]", encoding="utf-8")
    day = date(2020, 1, 1)
    for limit in [1, 5]:
        client = downloader(fake.handle)
        client._budget = limit
        commands.run(
            settings,
            new_run_id(),
            "backfill",
            reports.append,
            client=client,
            topics=path,
            source="per_article",
            start=day,
            end=day,
        )
    assert reports[0]["status"] == "budget_exhausted"
    assert reports[1]["stored"] == 1 and len(fake.requests) == 2
    for source in ["top", "metadata"]:
        commands.run(
            settings,
            new_run_id(),
            "backfill",
            reports.append,
            client=downloader(fake.handle),
            topics=path,
            source=source,
            start=day,
            end=day,
        )
    assert reports[-1]["stored"] == 2
    with pytest.raises(ConfigError):
        commands.run(settings, new_run_id(), "daily", reports.append)


def test_compact(lake: LocalLake) -> None:
    now = date(2020, 2, 1)
    run = "20200101T000000Z-000000"
    plan.save_days(lake, run, [(run, utcnow(), P, now, "api", "ingested")])
    lost = "bronze/rejected/x/run=20180101T000000Z-000000/test"
    lake.write_bytes(lost, b"bad")
    assert lost in compact(lake, now, 30)
    assert read_table(lake.path("ops/ingest_days/month=2020-01.parquet"))[0][0] == run
    assert not compact(lake, now, 30)
    with pytest.raises(ConfigError):
        compact(lake, now, 30, "2020-02")


def test_config_and_plan(tmp_path: Path) -> None:
    for name in [
        "checkpoint_minutes",
        "max_runtime_minutes",
        "daily_request_budget",
        "max_catchup_days",
        "bronze_dump_retention_days",
    ]:
        with pytest.raises(ValidationError):
            IngestSettings.model_validate({name: 0})
    assert decision.primary(tmp_path / "missing") == "pageviews_api"
    m = decision.Measured(
        exact_match_share=0.99,
        p99_rel_diff=0.01,
        bias_overall=0.001,
        bias_max_stratum=0.005,
        redirect_behavior="both",
    )
    assert decision.decide(m) == "dump_daily"
    assert decision.decide(m.model_copy(update={"redirect_behavior": "unknown"})) == "pageviews_api"
    with pytest.raises(ConfigError):
        plan.work("top", [], date(2020, 1, 2), date(2020, 1, 1))
    ticks = iter([0.0, 1801.0, 18001.0])
    saved = []
    with downloader(FakeWikimedia().handle) as client:
        session = Session(Settings(), client, saved.append, clock=lambda: next(ticks))
        session.tick()
        assert saved == [set()]
        with pytest.raises(BudgetExhaustedError):
            session.tick()
