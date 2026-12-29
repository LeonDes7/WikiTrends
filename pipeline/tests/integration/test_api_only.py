from datetime import timedelta
from pathlib import Path

import httpx
import pytest

from tests.fakes.fake_wikimedia import FakeWikimedia
from tests.unit.test_download import downloader
from wikitrends.config import IngestSettings, Settings
from wikitrends.ingest import daily, seeding
from wikitrends.ingest.backfill import Session
from wikitrends.runctx import utcnow


@pytest.mark.parametrize("missing", [True, False])
def test_primary_retry(tmp_path: Path, missing: bool) -> None:
    fake = FakeWikimedia()
    day = utcnow().date() - timedelta(days=1)
    p = "en.wikipedia"
    with downloader(fake.handle) as client:
        s = Session(Settings(ingest=IngestSettings(max_topics=1)), client, print)
        (tmp_path / "categories.yaml").write_text("categories: {}", encoding="utf8")
        (tmp_path / "topics").mkdir()
        (tmp_path / "topics/a.yaml").write_text(
            'add: [{qid: Q2, title: X}, {qid: Q1, title: " A B ", former_titles: [" Z Y "]}]',
            encoding="utf8",
        )
        seeding.seed(s.meta, p, tmp_path, s.cfg)
        assert not fake.requests
        assert seeding.tracked(s.lake, p) == {"A_B", "Z_Y"}
        if missing:
            fake.queue.append(
                httpx.Response(
                    200,
                    json={
                        "items": [
                            {
                                "project": p,
                                "agent": "user",
                                "access": "all-access",
                                "granularity": "daily",
                                "timestamp": (day - timedelta(days=1)).strftime("%Y%m%d00"),
                                "views": 0,
                                "article": "A_B",
                            }
                        ]
                    },
                )
            )
        else:
            fake.error(404)
        daily.daily(s, p)
        assert s.days[-1][-1] == "not_available"
        s.flush()
        fake.queue.append(
            httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "project": p,
                            "agent": "user",
                            "access": "all-access",
                            "granularity": "daily",
                            "timestamp": day.strftime("%Y%m%d00"),
                            "views": 0,
                            "article": "A_B",
                        }
                    ]
                },
            )
        )
        fake.error(404)
        daily.daily(s, p)
        assert s.days[-1][-1] == "ingested"
        assert len(fake.requests) == 4


def test_default_history(tmp_path: Path) -> None:
    from wikitrends.ingest.commands import run
    from wikitrends.runctx import new_run_id

    titles = tmp_path / "titles.yaml"
    titles.write_text("titles: [Earth]", encoding="utf8")
    end = utcnow().date() - timedelta(days=1)
    fake = FakeWikimedia()
    run(
        Settings(),
        new_run_id(),
        "backfill",
        print,
        source="per_article",
        topics=titles,
        end=end,
        client=downloader(fake.handle),
    )
    assert fake.requests[0].url.path.endswith(f"/{end - timedelta(days=1095):%Y%m%d}/{end:%Y%m%d}")


@pytest.mark.parametrize(("missing", "expected"), [(1, "ingested"), (2, "not_available")])
def test_threshold(missing: int, expected: str) -> None:
    from wikitrends.lake.table import write_table

    fake = FakeWikimedia()
    p = "en.wikipedia"
    with downloader(fake.handle) as client:
        s = Session(Settings(), client, print)
        write_table(
            s.lake.path("bronze/seeds/run=test/candidates.parquet"),
            seeding.SCHEMA,
            [(1, p, f"Q{i}", f"A{i}", "science", "manual", [], [], []) for i in range(20)],
        )
        for _ in range(missing):
            fake.error(404)
        daily.daily(s, p)
        assert s.days[-1][-1] == expected
        assert len(fake.requests) == 20
        assert all("/per-article/" in r.url.path for r in fake.requests)
