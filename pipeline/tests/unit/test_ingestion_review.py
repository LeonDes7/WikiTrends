from datetime import date
from pathlib import Path

import httpx
import pytest
from pydantic import ValidationError

from tests.fakes.fake_wikimedia import FakeWikimedia
from tests.unit.test_download import URL, downloader
from tests.unit.test_http import FakeTime
from wikitrends.bronze.writer import BronzeWriter
from wikitrends.config import IngestSettings, Settings, UserAgentSettings
from wikitrends.http.client import BudgetExhaustedError, DownloadNotFoundError, WikimediaClient
from wikitrends.lake.local import LocalLake
from wikitrends.lake.table import read_table
from wikitrends.ops.metrics import RunRecorder, run_key
from wikitrends.runctx import new_run_id
from wikitrends.sources import contracts as c
from wikitrends.sources.pageviews_api import fetch_history
from wikitrends.sources.titles import title_key


def test_shapes() -> None:
    fake = FakeWikimedia()
    with downloader(fake.handle) as client:
        base = "https://en.wikipedia.org/w/api.php?action=query"
        query = c.ActionResponse.model_validate(client.get(base + "&titles=A_B").json())
        assert query.batchcomplete and query.query.normalized[0].fromencoded is False
        assert (
            c.SiteInfo.model_validate(client.get(base + "&meta=siteinfo").json()).query.namespaces[
                "1"
            ]["id"]
            == 1
        )
        assert (
            c.Entities.model_validate(
                client.get("https://www.wikidata.org/w/api.php?action=wbgetentities&ids=Q1").json()
            )
            .entities["Q1"]
            .claims["P31"]
        )
    for ch in ("ß", "ﬂ", "ﬁ"):
        assert title_key("en.wikipedia", ch + "x", "first-letter") == ch + "x"


@pytest.mark.parametrize("error", [500, 502, 0, 404])
def test_retry(error: int, tmp_path: Path) -> None:
    fake = FakeTime()

    def respond(req: httpx.Request) -> httpx.Response:
        if not fake.sleeps:
            if error == 0:
                raise httpx.ReadError("reset")
            return httpx.Response(error)
        return httpx.Response(200, content=b"x")

    with WikimediaClient(
        Settings(user_agent=UserAgentSettings(contact="https://example.org")),
        clock=fake.clock,
        sleep=fake.sleep,
        transport=httpx.MockTransport(respond),
    ) as client:
        if error == 404:
            with pytest.raises(DownloadNotFoundError):
                client.download(URL, tmp_path / "dump", logical_key="x")
            assert client.requests_sent == 1
        else:
            assert client.download(URL, tmp_path / "dump", logical_key="x").bytes == 1
            assert client.requests_sent == 2 and sum(fake.sleeps) >= 5


def test_restart_and_size(lake: LocalLake) -> None:
    with pytest.raises(ValidationError):
        IngestSettings(batch_max_bytes=0)
    fake = FakeWikimedia()
    with downloader(fake.handle) as client:
        writer = BronzeWriter(lake, client.run_id, IngestSettings(batch_max_bytes=1))
        for _ in range(2):
            result = fetch_history(
                client, writer, "en.wikipedia", "Meta_Platforms", end=date(2020, 1, 1)
            )
            assert result.outcome == "no_data"
            assert len(list(lake.iter_keys("bronze/pageviews_api/"))) == 1
            writer = BronzeWriter(lake, new_run_id(), IngestSettings())
        writer.flush()
        assert client.requests_sent == 1
        assert writer.index.has(result.source, result.project, result.logical_key)


def test_budget_stop(lake: LocalLake) -> None:
    fake = FakeWikimedia()
    with WikimediaClient(
        Settings(user_agent=UserAgentSettings(contact="https://example.org")),
        transport=fake.transport,
        budget=1,
    ) as client:
        writer = BronzeWriter(lake, client.run_id, IngestSettings())
        with (
            pytest.raises(BudgetExhaustedError),
            RunRecorder(lake, client.run_id, "backfill", "abc"),
        ):
            for name in ["X", "Y"]:
                fetch_history(
                    client,
                    writer,
                    "en.wikipedia",
                    name,
                    start=date(2020, 1, 1),
                    end=date(2020, 1, 1),
                )
        assert read_table(lake.path(run_key(client.run_id)))[0][2:4] == ("budget_exhausted", 0)
        assert list(lake.iter_keys("bronze/_index/"))


def test_recover_stored_after_index_crash(lake: LocalLake, monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeWikimedia()
    with downloader(fake.handle) as client:
        writer = BronzeWriter(lake, client.run_id, IngestSettings())

        def crash() -> None:
            raise OSError("simulated index failure")

        monkeypatch.setattr(writer.index, "save", crash)
        record = fetch_history(
            client, writer, "en.wikipedia", "X", start=date(2020, 1, 1), end=date(2020, 1, 1)
        )
        with pytest.raises(OSError, match="index failure"):
            writer.flush()
        recovered = BronzeWriter(lake, new_run_id(), IngestSettings())
        assert recovered.index.has(record.source, record.project, record.logical_key)
        recovered.flush()
        assert len(list(lake.iter_keys("bronze/pageviews_api/"))) == 1
