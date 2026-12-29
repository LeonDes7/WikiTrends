from datetime import timedelta
from pathlib import Path
from shutil import copyfile

import pytest

from tests.fakes.fake_wikimedia import FakeWikimedia
from tests.fakes.warehouse import synthetic
from tests.unit.test_download import downloader
from wikitrends.cli import main
from wikitrends.config import Settings
from wikitrends.export.contracts import SCHEMAS, Freshness
from wikitrends.ingest import commands, plan
from wikitrends.lake.local import LocalLake
from wikitrends.runctx import new_run_id, utcnow
from wikitrends.snapshots import build_store


@pytest.mark.dbt
def test_daily_transaction(monkeypatch: pytest.MonkeyPatch) -> None:
    cfg = Settings()
    root = cfg.lake_root
    synthetic(root)
    Path("config").mkdir()
    categories = Path("config/categories.yaml")
    copyfile(SCHEMAS.parent / categories, categories)
    fake = FakeWikimedia()
    monkeypatch.setenv("WIKITRENDS_LIVE", "1")
    monkeypatch.setenv("WIKITRENDS_USER_AGENT__CONTACT", "https://example.org")
    monkeypatch.setattr(
        commands, "WikimediaClient", lambda settings, budget: downloader(fake.handle)
    )
    args = ["run", "--project", "en.wikipedia", "--final-attempt", "--out", "site"]
    fake.error(404)
    fake.error(404)
    assert main(args) == 4
    assert not Path("site/data").exists()
    assert main(args) == 0
    freshness = Path("site/data/v1/meta/freshness.json")
    assert Freshness.model_validate_json(freshness.read_bytes()).topic_count == 5
    assert main(args) == 4
    assert build_store(cfg).latest_valid() is None
    now = utcnow()
    run = new_run_id()
    plan.save_days(
        LocalLake(root),
        run,
        [(run, now, "en.wikipedia", now.date() - timedelta(days=1), "api", "not_available")],
    )
    categories.write_text("categories: {movies: {}}", encoding="utf8")
    saved = {
        p: p.read_bytes()
        for folder in [Path("site"), root]
        for p in folder.rglob("*")
        if p.is_file()
    }
    before = len(fake.requests)
    assert main([*args, "--allow-shrink"]) == 4
    assert len(fake.requests) > before
    assert all(p.read_bytes() == body for p, body in saved.items())
    assert build_store(cfg).latest_valid() is None
