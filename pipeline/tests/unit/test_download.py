from collections.abc import Callable
from pathlib import Path

import httpx
import pytest

from tests.unit.test_http import FakeTime
from wikitrends.config import Settings, UserAgentSettings
from wikitrends.errors import UpstreamError
from wikitrends.http.client import WikimediaClient

URL = "https://dumps.wikimedia.org/test"


def downloader(handler: Callable[[httpx.Request], httpx.Response]) -> WikimediaClient:
    ft = FakeTime()
    return WikimediaClient(
        Settings(user_agent=UserAgentSettings(contact="https://example.org")),
        transport=httpx.MockTransport(handler),
        clock=ft.clock,
        sleep=ft.sleep,
    )


def test_truncated(tmp_path: Path) -> None:
    dest = tmp_path / "dump"
    dest.write_bytes(b"old")
    before = set(tmp_path.iterdir())
    with downloader(
        lambda _: httpx.Response(200, content=b"a", headers={"Content-Length": "2"})
    ) as client:
        with pytest.raises(UpstreamError, match="incomplete_download"):
            client.download(URL, dest, logical_key="dump")
        assert client.requests_sent == 4
        assert dest.read_bytes() == b"old"
        assert set(tmp_path.iterdir()) == before


def test_head() -> None:
    with downloader(lambda req: httpx.Response(404 if req.method == "HEAD" else 400)) as client:
        assert client.head(URL, logical_key="dump", source="dump").status == 404


def test_attempts_and_cache() -> None:
    replies = iter([404, 503, 200, 200, 200])
    with downloader(lambda _: httpx.Response(next(replies), json={})) as client:
        key = "top_api|en.wikipedia|all-access|2020-01-01"
        for _ in range(3):
            client.get(URL, source="top_api", logical_key=key, immutable=True)
        assert [r.status for r in client.request_log] == [404, 503, 200]
        assert [r.attempt for r in client.request_log] == [1, 1, 2]
        for _ in range(2):
            assert not client.get(URL, logical_key="2099-01-01", immutable=True).from_cache
        assert client.requests_sent == 5


@pytest.mark.parametrize(
    "status,headers",
    [
        (404, {}),
        (206, {"content-range": "bytes 0-0/2"}),
        (200, {"content-length": "bad"}),
        (200, {"content-length": "0"}),
    ],
)
def test_invalid_download(tmp_path: Path, status: int, headers: dict[str, str]) -> None:
    with downloader(lambda _: httpx.Response(status, content=b"x", headers=headers)) as client:
        with pytest.raises(UpstreamError):
            client.download(URL, tmp_path / "file", logical_key="dump")
        assert client.request_log[0].error_class == (
            "DownloadNotFoundError" if status == 404 else "UpstreamError"
        )


def test_transport_failure(tmp_path: Path) -> None:
    def reset(_: httpx.Request) -> httpx.Response:
        raise httpx.ReadError("reset")

    with downloader(reset) as client:
        with pytest.raises(UpstreamError):
            client.download(URL, tmp_path / "file", logical_key="dump", max_resumes=1)
        assert len(client.request_log) == 2
        assert client.request_log[1].error_class == "ReadError"


def test_hold_and_malformed_date(tmp_path: Path) -> None:
    statuses = iter([503, 200, 200])
    with downloader(lambda _: httpx.Response(next(statuses), content=b"x")) as client:
        client.download(URL, tmp_path / "file", logical_key="dump")
        assert client.request_log[0].outcome == "retry"
        assert not client.get(URL, immutable=True, logical_key="metadata").from_cache
