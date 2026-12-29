from pathlib import Path

from tests.fakes.fake_wikimedia import FakeWikimedia
from tests.unit.test_download import URL, downloader


def test_fake_dump(tmp_path: Path) -> None:
    fake = FakeWikimedia()
    fake.cuts.append(3)
    with downloader(fake.handle) as client:
        assert client.head(URL, logical_key="dump", source="dump_daily").ok
        assert (
            client.download(URL, tmp_path / "test", logical_key="dump").path.read_bytes()
            == fake.dump
        )
        assert fake.requests[-1].headers["Range"] == "bytes=3-"
