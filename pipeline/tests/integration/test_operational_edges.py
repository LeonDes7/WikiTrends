import gzip
from datetime import date, timedelta
from pathlib import Path

import httpx
import pytest

from tests.fakes.fake_wikimedia import FakeWikimedia
from tests.property.test_orchestration import record
from tests.unit.test_download import URL, downloader
from wikitrends.bronze.index import BronzeIndex, IndexRow, index_key
from wikitrends.config import IngestSettings, Settings
from wikitrends.errors import ConfigError, UpstreamError
from wikitrends.http.cache import ResponseCache
from wikitrends.ingest import commands, daily, plan, seeding
from wikitrends.ingest.backfill import Session
from wikitrends.ingest.compact import compact
from wikitrends.lake.local import LocalLake
from wikitrends.lake.table import write_table
from wikitrends.runctx import new_run_id, utcnow
from wikitrends.sources import dumps
from wikitrends.sources.top_api import fetch_day
from wikitrends.sources.wikidata import entities, wdqs

P = "en.wikipedia"
DAY = utcnow().date() - timedelta(days=1)


def test_bad_metadata(tmp_path: Path) -> None:
    fake = FakeWikimedia()
    with downloader(fake.handle) as client:
        s = Session(Settings(ingest=IngestSettings(use_dumps=True)), client, print)
        fake.error(400)
        with pytest.raises(UpstreamError):
            wdqs(s.meta, "bad")
        fake.error(400)
        with pytest.raises(UpstreamError):
            entities(s.meta, ["Q1"], [P])
        for _ in range(2):
            fake.queue.append(
                httpx.Response(200, json={"query": {"pages": []}, "continue": {"continue": "x"}})
            )
        with pytest.raises(UpstreamError):
            s.meta.redirects_to(P, "A")
        fake.error(400)
        with pytest.raises(dumps.DataQualityError):
            dumps.probe_latest(client, DAY)
        with pytest.raises(ConfigError):
            client.download(URL, tmp_path / "bad", logical_key="test", max_resumes=10)
        fake.error(403)
        with pytest.raises(UpstreamError):
            client.download(URL, tmp_path / "bad", logical_key="test")
        (tmp_path / "categories.yaml").write_text("categories: {x: {class: bad}}", encoding="utf-8")
        with pytest.raises(ConfigError):
            seeding.seed(s.meta, P, tmp_path, IngestSettings(use_dumps=True, discovery=True))


def test_compact_and_repoint(lake: LocalLake) -> None:
    run = "20200101T000000Z-000000"
    k = f"bronze/top_api/project={P}/batch={run}-1.ndjson.gz"
    lake.write_bytes(k, gzip.compress(record("k", run).model_dump_json().encode() + b"\n"))
    idx = BronzeIndex(lake)
    row = IndexRow("top_api", P, "k", "stored", k, 1, run, utcnow())
    idx.update(
        [row, IndexRow("top_api", P, "k", "stored", k, 1, run, utcnow() - timedelta(hours=1))]
    )
    idx.save()
    lake.write_bytes(f"other/run={run}/x", b"x")
    assert compact(lake, DAY, 30) == {k}
    current = BronzeIndex(lake).lookup("top_api", P, "k")
    assert current and "month=" in current.object_key
    assert gzip.decompress(lake.read_bytes(current.object_key))
    write_table(
        lake.path(index_key("top_api", P)),
        "a varchar,b varchar,c varchar,d varchar,e varchar,f varchar",
        [("a",) * 6],
    )
    with pytest.raises(TypeError):
        BronzeIndex(lake).has("top_api", P, "a")


def test_realistic_seed(tmp_path: Path) -> None:
    fake = FakeWikimedia()
    with downloader(fake.handle) as client:
        s = Session(Settings(ingest=IngestSettings(use_dumps=True)), client, print)
        fetch_day(client, s.writer, s.gaps, P, DAY)
        fetch_day(client, s.writer, s.gaps, P, date(2020, 1, 1))
        s.writer.flush()
        data = s.lake.path(f"bronze/dump_daily/project={P}/date={DAY}/extract.parquet")
        write_table(
            data,
            "a int,b int,c int,d int,e varchar,f int,g int,h int",
            [(1, 2, 3, 4, "Meta", 6, 7, 8)],
        )
        (tmp_path / "categories.yaml").write_text("categories: {}", encoding="utf-8")
        results = seeding.seed(s.meta, P, tmp_path, IngestSettings(use_dumps=True, discovery=True))
        assert results and results[0].reason == "recent top"
        assert not seeding.tracked(s.lake, "ja.wikipedia")
        assert seeding.tracked(s.lake, P, all_redirects=True)
        assert not plan.history(s.lake, "ja.wikipedia")
        plan.save_days(s.lake, s.run, [(s.run, utcnow(), P, DAY, "api", "ingested")])
        assert not plan.history(s.lake, "ja.wikipedia")
        assert daily.compare(s, P, DAY, {"X"}, [], api=False)
        fake.error(404)
        assert daily.compare(s, P, DAY, {"Y"}, [], api=True)
        fake.error(400)
        assert not daily.compare(s, P, DAY, {"Z"}, [], api=True)


def test_failover(monkeypatch: pytest.MonkeyPatch) -> None:
    with downloader(FakeWikimedia().handle) as client:
        s = Session(Settings(ingest=IngestSettings(use_dumps=True)), client, print)
        monkeypatch.setattr(daily, "extract", lambda *args: None)
        assert daily.process(s, P, DAY, primary="dump_daily", final=False)[1] == "not_available"
        monkeypatch.setattr(daily, "extract", lambda *args: [])
        monkeypatch.setattr(daily, "compare", lambda *args, **kwargs: False)
        for final, status in [(True, "fallback"), (False, "not_available")]:
            assert daily.process(s, P, DAY, primary="pageviews_api", final=final)[1] == status
    with pytest.raises(ConfigError):
        commands.run(Settings(), new_run_id(), "daily", print, project="bad")
    with pytest.raises(ConfigError):
        commands.run(
            Settings(),
            new_run_id(),
            "backfill",
            print,
            source="metadata",
            client=downloader(FakeWikimedia().handle),
        )


def test_cache_url(tmp_path: Path) -> None:
    cache = ResponseCache(tmp_path)
    cache.put("x", 200, b"\xff")
    assert cache.get("x") is None
    cache.put("x", 200, b"ok")
    cache._path("x").write_text('{"url":"wrong"}', encoding="utf-8")
    assert cache.get("x") is None
