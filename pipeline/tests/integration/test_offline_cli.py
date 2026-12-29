"""Synthetic integration checks shared with the offline CI job."""

import bz2
from datetime import timedelta
from pathlib import Path

import pytest

from tests.fakes.fake_wikimedia import FakeWikimedia
from tests.unit.test_download import downloader
from wikitrends.cli import main
from wikitrends.config import Settings
from wikitrends.errors import ConfigError
from wikitrends.ingest import commands, decision, plan
from wikitrends.lake.local import LocalLake
from wikitrends.runctx import new_run_id, utcnow
from wikitrends.snapshots import build_store


def test_offline_cli(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeWikimedia()
    fake.dump = bz2.compress(b"en.wikipedia Meta_Platforms desktop 1000 A1000")

    def factory(settings: Settings, budget: int):
        result = downloader(fake.handle)
        result._budget = budget
        return result

    monkeypatch.setattr(commands, "WikimediaClient", factory)
    monkeypatch.setenv("WIKITRENDS_LIVE", "1")
    monkeypatch.setenv("WIKITRENDS_USER_AGENT__CONTACT", "https://example.org")
    Path("config").mkdir()
    Path("config/categories.yaml").write_text(
        "categories: {people: {class: Q5, cap: 1}}", encoding="utf-8"
    )
    assert main(["ingest", "seed"]) == 0
    assert (
        main(["backfill", "--source", "per_article", "--from", "2023-01-01", "--to", "2023-01-02"])
        == 0
    )
    assert main(["ingest", "daily"]) == 0
    assert main(["ops", "compact"]) == 0


def test_restore_prefixes(tmp_path: Path) -> None:
    cfg = Settings()
    store = build_store(cfg)
    lake = LocalLake(cfg.lake_root)
    assert not commands.restore(cfg, store, lake, daily_run=True)
    old = "bronze/dump_daily/project=p/date=2020-01-01/extract.parquet"
    current = f"bronze/dump_daily/project=p/date={utcnow().date()}/extract.parquet"
    batch = "bronze/top_api/project=p/batch=20200101T000000Z-000000-1.ndjson.gz"
    api = [
        "bronze/pageviews_api/project=p/" + name + ".ndjson.gz"
        for name in ("batch=new", "month=2020-01")
    ]
    for k in [*api, old, current, batch, "ops/test", "state/slugs.parquet"]:
        lake.write_bytes(k, b"test")
    store.publish(lake, run_id=new_run_id(), git_sha="unknown")
    dest = LocalLake(tmp_path / "copy")
    assert commands.restore(cfg, store, dest, daily_run=True, seed_run=True) == {old}
    assert not any(dest.exists(key) for key in api)
    commands.restore(cfg, store, dest, daily_run=False, include_bronze_api=True)
    assert all(dest.exists(key) for key in api)
    assert dest.exists(current) and dest.exists(batch) and dest.exists("state/slugs.parquet")


def test_decision(tmp_path: Path) -> None:
    file = tmp_path / "source.yaml"
    file.write_text("bad", encoding="utf-8")
    with pytest.raises(ConfigError):
        decision.primary(file)
    body = """schema_version: 1
primary_daily_source: dump_daily
decided_on: 2020-01-01
study_commit: 'aaaaaaa'
report: test
measured: {exact_match_share: 1, p99_rel_diff: 0, bias_overall: 0,
  bias_max_stratum: 0, redirect_behavior: both}
"""
    file.write_text(body, encoding="utf-8")
    assert decision.primary(file) == "dump_daily"
    file.write_text(body.replace("both", "unknown"), encoding="utf-8")
    with pytest.raises(ConfigError):
        decision.primary(file)
    file.write_text("titles: [A]", encoding="utf-8")
    assert plan.topic_file(file) == {"A"}
    file.write_text("bad", encoding="utf-8")
    with pytest.raises(ConfigError):
        plan.topic_file(file)


def test_replacement(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("WIKITRENDS_INGEST__USE_DUMPS", "true")
    cfg = Settings()
    fake = FakeWikimedia()
    monkeypatch.setattr(decision, "primary", lambda path: "dump_daily")
    today = utcnow().date() - timedelta(days=1)
    fake.error(404)
    fake.error(404)
    fake.error(404)
    fake.error(404)
    fake.error(404)
    lake = LocalLake(cfg.lake_root)
    commands.run(cfg, new_run_id(), "daily", print, client=downloader(fake.handle), final=True)
    assert plan.history(lake, "en.wikipedia")[today] == "fallback"
    fake.dump = bz2.compress(b"en.wikipedia A desktop 1000 A1000")
    commands.run(cfg, new_run_id(), "daily", print, client=downloader(fake.handle))
    assert plan.history(lake, "en.wikipedia")[today] == "ingested"
