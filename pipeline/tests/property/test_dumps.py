import bz2
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from pydantic import ValidationError
from tests.fakes.fake_wikimedia import FakeWikimedia
from tests.unit.test_download import downloader

from wikitrends.lake.local import sha256_file
from wikitrends.lake.table import read_table
from wikitrends.sources import dumps as d

DAY = date(2020, 1, 1)
P = "en.wikipedia"


@settings(max_examples=100, deadline=None)
@given(st.lists(st.binary(max_size=200), min_size=1, max_size=6))
def test_property_6_integrity(parts: list[bytes]) -> None:
    with TemporaryDirectory() as root:
        path = Path(root) / "d"
        compressed = b"".join(bz2.compress(b) for b in parts)
        path.write_bytes(compressed)
        assert b"".join(d.decompress(path)) == b"".join(parts)
        for bad in [compressed[:-1], compressed + b"x", b""]:
            path.write_bytes(bad)
            with pytest.raises(d.DataQualityError):
                list(d.decompress(path))


@settings(max_examples=100)
@given(
    st.text(alphabet="a界ß¿%'#東京", min_size=1),
    st.lists(st.integers(0, 10000), min_size=24, max_size=24),
    st.booleans(),
)
def test_property_7_line(title: str, hours: list[int], with_id: bool) -> None:
    encoded = "".join(chr(i + 65) + str(v) for i, v in enumerate(hours))
    page = "4 " if with_id else ""
    row = d.parse(f"{P} {title} {page}desktop {sum(hours)} {encoded}".encode())
    assert row == d.Row(P, title, 4 if with_id else None, "desktop", sum(hours), hours)


def extract(
    root: Path, body: bytes, tracked: set[str]
) -> tuple[list[tuple[object, ...]], d.Counts, str]:
    src = root / "file"
    src.write_bytes(bz2.compress(body))
    n = src.stat().st_size
    target = root / "out"
    _, counts = d.extract_day(
        d.Download(src, n, sha256_file(src), None, n),
        DAY,
        P,
        tracked,
        target,
        settings=d.IngestSettings(dump_top_n=1),
        run_id="r",
        namespaces={"Talk"},
    )
    return read_table(target), counts, sha256_file(target)


@settings(max_examples=100, deadline=None)
@given(st.integers(1, 999), st.integers(1, 999), st.booleans())
def test_property_8_extract(a: int, b: int, track: bool) -> None:
    body = (
        f'{P} "A" desktop {a} A{a}\n{P} B mobile-web {b} B{b}\n'
        f"{P} B desktop 1 A1\n{P} Talk:X desktop 5000 A5000\nja.wikipedia X desktop 1 A1\n"
    ).encode() + b"en.wikipedia \xff desktop 1 A1\nen.wikipedia bad\n"
    with TemporaryDirectory() as root:
        tracked = {"B"} if track else set()
        rows, c, _ = extract(Path(root), body, tracked)
        assert {r[4] for r in rows} == tracked | ({'"A"'} if a >= b + 1 else {"B"})
        assert c.dropped == 6 - len(rows) and c.rows_bad_utf8 == c.rows_malformed == 1


@settings(max_examples=100, deadline=None)
@given(st.integers(1, 10000))
def test_property_9_deterministic(n: int) -> None:
    with TemporaryDirectory() as root:
        body = f"{P} 東京 null desktop {n} A{n}".encode()
        assert extract(Path(root), body, set())[2] == extract(Path(root), body, set())[2]


def test_probe() -> None:
    for invalid in ({"projects": []}, {"max_memory_mb": 0}, {"dump_top_n": 0}):
        with pytest.raises(ValidationError):
            d.IngestSettings.model_validate(invalid)
    fake = FakeWikimedia()
    with downloader(fake.handle) as client:
        fake.error(404)
        assert d.probe_latest(client, DAY) == date(2019, 12, 31)
        fake.error(404)
        with d.download_day(client, DAY) as missing:
            assert missing is None
        with pytest.raises(d.DataQualityError), d.download_day(client, DAY, "bogus"):
            pytest.fail()
        with d.download_day(client, DAY) as ok:
            assert ok and ok.path.exists()
        assert not ok.path.exists()
