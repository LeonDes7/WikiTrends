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
