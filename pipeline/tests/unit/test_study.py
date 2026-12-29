import bz2
from datetime import date
from pathlib import Path

import httpx
import pytest

from tests.fakes.fake_wikimedia import FakeWikimedia
from tests.unit.test_download import downloader
from wikitrends.bronze.writer import BronzeWriter
from wikitrends.config import IngestSettings
from wikitrends.errors import DataQualityError, UpstreamError
from wikitrends.ingest import study as s
from wikitrends.lake.local import LocalLake
from wikitrends.lake.table import write_table
from wikitrends.sources.mediawiki import Metadata

DAY = date(2026, 12, 20)


def test_metrics() -> None:
    assert s.metrics([(None, 10), (2, 5)]) == {}
    result = s.metrics([(10, 10), (22, 20), (4, None)])
    assert result == pytest.approx(
        {"n": 2, "median": 0.05, "exact_match_share": 0.5, "p99": 0.1, "bias": 2 / 30}
    )
    assert len(s.dates(DAY)) == 15


def test_sample() -> None:
    pools = {
        key: [key + str(i) for i in range(60)]
        for key in ["high", "medium", "low", "non_ascii", "ja"]
    }

    def redirects(t: str) -> list[str]:
        return [t + "alias"]

    topics = s.select(pools, redirects, 123)
    assert topics == s.select(pools, redirects, 123)
    assert len(topics) == 120
    with pytest.raises(DataQualityError):
        s.select(pools, lambda _: [], 123)
    with pytest.raises(DataQualityError):
        s.select({**pools, "low": []}, redirects, 123)


def test_pool(lake: LocalLake, tmp_path: Path) -> None:
    fake = FakeWikimedia()
    fake.dump = bz2.compress(b"en.wikipedia X desktop 11111 A11111\nja.wikipedia Y desktop 5 A5")
    with downloader(fake.handle) as client:
        meta = Metadata(client, BronzeWriter(lake, client.run_id, IngestSettings()))
        assert s.pool(meta, DAY, tmp_path)["high"] == ["X"]
        fake.error(404)
        with pytest.raises(UpstreamError):
            s.pool(meta, DAY, tmp_path)


def test_pair_unit(tmp_path: Path) -> None:
    fake = FakeWikimedia()
    fake.dump = bz2.compress(
        b"en.wikipedia X 1 desktop 2 A2\nen.wikipedia Y desktop 1 A1\nfr.wikipedia Z desktop 1 A1"
    )
    topic = s.Topic(project=s.EN, title="X", stratum="low")
    with downloader(fake.handle) as client:
        data = s.api(client, topic, "all-access", DAY, DAY)
        assert data["2026122000"] == 10
        fake.error(404)
        assert not s.api(client, topic, "desktop", DAY, DAY)
        fake.error(400)
        with pytest.raises(UpstreamError):
            s.api(client, topic, "desktop", DAY, DAY)
        fake.queue.append(httpx.Response(200, content=fake.dump))
        for _ in range(4):
            fake.error(404)
        values = {(s.EN, "X", a): data for a in s.ACCESSES}
        pairs = s.compare_day(client, DAY, [topic], values, hourly=True)
        assert len(pairs) == 100
        fake.error(404)
        with pytest.raises(UpstreamError):
            s.compare_day(client, DAY, [topic], values, hourly=False)
    table = tmp_path / "example.parquet"
    report = tmp_path / "example.md"
    write_table(table, s.SCHEMA, [])
    with pytest.raises(DataQualityError):
        s.render(table, report)
    write_table(table, s.SCHEMA, pairs)
    s.render(table, report)
    assert "overall" in report.read_text(encoding="utf-8")


def test_synthetic_inputs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from wikitrends.config import Settings

    pools = {
        k: [k + str(i) for i in range(60)] for k in ["high", "medium", "low", "non_ascii", "ja"]
    }
    monkeypatch.setattr(s, "pool", lambda *args: pools)
    monkeypatch.setattr(Metadata, "redirects_to", lambda self, p, t: [t, t + "_alias"])
    sample = tmp_path / "selection.yml"
    days = tmp_path / "calendar.yml"
    with downloader(FakeWikimedia().handle) as client:
        generated = s.inputs(Settings(), sample, days, client, tmp_path)
        assert generated == s.inputs(Settings(), sample, days, client, tmp_path)
    report = tmp_path / "sample.md"
    s.export(
        tmp_path,
        [(s.EN, s.RENAME[0], "redirect", DAY, "all-access", None, 12, 10, "123", "name")],
        report,
    )
    assert "123" in report.read_text(encoding="utf-8")
    assert (tmp_path / "pairs.csv").exists()


def test_wrong_title() -> None:
    fake = FakeWikimedia()
    fake.queue.append(
        httpx.Response(
            200,
            json={
                "items": [
                    {
                        "article": "wrong",
                        "project": s.EN,
                        "agent": "user",
                        "access": "all-access",
                        "granularity": "daily",
                        "views": 10,
                    }
                ]
            },
        )
    )
    with downloader(fake.handle) as client, pytest.raises(DataQualityError):
        s.api(client, s.Topic(title="X", project=s.EN, stratum="low"), "all-access", DAY, DAY)
