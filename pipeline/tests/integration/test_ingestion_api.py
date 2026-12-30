from datetime import date

import httpx
import pytest
from pydantic import ValidationError

from tests.fakes.fake_wikimedia import FakeWikimedia
from tests.unit.test_download import downloader
from wikitrends.bronze.writer import BronzeWriter
from wikitrends.config import IngestSettings
from wikitrends.lake.local import LocalLake
from wikitrends.sources.pageviews_api import fetch_history

PROJECT = "en.wikipedia"
DAY = date(2021, 10, 27)


def test_history(lake: LocalLake) -> None:
    fake = FakeWikimedia()
    with pytest.raises(ValidationError):
        IngestSettings.model_validate({"agent": "unknown"})
    with downloader(fake.handle) as client:
        writer = BronzeWriter(lake, client.run_id, IngestSettings())

        def get(title: str):
            return fetch_history(client, writer, PROJECT, title, start=DAY, end=DAY)

        assert get("Facebook,_Inc.").outcome == "stored"
        assert get("Meta_Platforms").outcome == "no_data"
        assert get("Wuthering_Waves").body is None
        assert get("東京/#?%").outcome == "stored"
        assert b"%2F%23%3F%25" in fake.requests[-1].url.raw_path
        fake.queue.append(httpx.Response(200, json={"items": []}))
        assert get("invalid").outcome == "contract_violation"
        assert any("rejected" in key for key in writer.flush())
        assert not writer.index.has(
            "pageviews_api", PROJECT, "pageviews_api|en.wikipedia|user|invalid|20211027|20211027"
        )


def test_flapping_day(lake: LocalLake) -> None:
    from wikitrends.ops.gap_ledger import GapLedger
    from wikitrends.sources.aggregate_api import fetch_total
    from wikitrends.sources.top_api import fetch_day

    fake = FakeWikimedia()
    with downloader(fake.handle) as client:
        writer = BronzeWriter(lake, client.run_id, IngestSettings())
        gaps = GapLedger(client.run_id)
        for _ in range(2):
            fake.error(404)
            assert fetch_day(client, writer, gaps, PROJECT, DAY).outcome == "no_data"
        fake.error(429)
        assert fetch_day(client, writer, gaps, PROJECT, DAY).outcome == "stored"
        assert [e.event for e in gaps.events] == ["gap_opened", "gap_attempt", "gap_closed"]
        fake.error(404)
        assert fetch_total(client, writer, PROJECT, DAY) is None
        assert fetch_total(client, writer, PROJECT, DAY) == 1000
        assert fetch_total(client, writer, PROJECT, DAY) == 1000
        fake.error(400)
        assert fetch_day(client, writer, gaps, PROJECT, DAY, refresh=True).outcome == "failed"
        assert len(gaps.events) == 3
        writer.flush()


def test_bad_and_unavailable(lake: LocalLake) -> None:
    fake = FakeWikimedia()
    with downloader(fake.handle) as client:
        writer = BronzeWriter(lake, client.run_id, IngestSettings())
        with pytest.raises(ValueError):
            fetch_history(client, writer, PROJECT, "x", start=DAY, end=date(2020, 1, 1))
        fake.error(200, "not JSON")
        assert fetch_history(client, writer, PROJECT, "x").outcome == "contract_violation"
        for _ in range(7):
            fake.error(503)
        assert fetch_history(client, writer, PROJECT, "y").outcome == "failed"


@pytest.mark.parametrize("payload", [[], {"items": []}, "not JSON", "<html>error</html>"])
def test_rejected_payload_is_not_reused(lake: LocalLake, payload) -> None:
    fake = FakeWikimedia()
    fake.queue.append(
        httpx.Response(200, text=payload)
        if isinstance(payload, str)
        else httpx.Response(200, json=payload)
    )
    with downloader(fake.handle) as client:
        writer = BronzeWriter(lake, client.run_id, IngestSettings())
        for outcome in ("contract_violation", "stored", "stored"):
            record = fetch_history(client, writer, PROJECT, "東京", start=DAY, end=DAY)
            assert record.outcome == outcome
        assert client.requests_sent == 2
