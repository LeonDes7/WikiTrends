"""Synthetic multistream dump, generated in scratch only."""

import bz2
from datetime import date
from pathlib import Path

from wikitrends.lake.local import sha256_file
from wikitrends.sources import dumps as d


def synthetic() -> bytes:
    body = b"".join(f"en.wikipedia Article_{i} desktop {i} A{i}\n".encode() for i in range(50000))
    return bz2.compress(body) + bz2.compress(
        (
            "en.wikipedia 東京 2 mobile-app 1 A1\n"
            "en.wikipedia Talk:X desktop 99999 A99999\nja.wikipedia Other desktop 1 A1\n"
            "en.wikipedia bad\nen.wikipedia Mismatch desktop 4 A3\n"
        ).encode()
    )


def test_synthetic(tmp_path: Path) -> None:
    path = tmp_path / "fake"
    path.write_bytes(synthetic())
    n = path.stat().st_size
    dest = tmp_path / "out"
    meta, counts = d.extract_day(
        d.Download(path, n, sha256_file(path), None, n),
        date(2020, 1, 1),
        "en.wikipedia",
        {"東京"},
        dest,
        settings=d.IngestSettings(dump_top_n=1),
        run_id="x",
        namespaces={"Talk"},
    )
    assert meta.rows_project_total == 50004
    assert counts.rows_hourly_mismatch == counts.rows_malformed == 1
    with d.duckdb.connect() as db:
        assert db.read_parquet(str(dest)).project("title_key").fetchall() == [
            ("Article_49999",),
            ("東京",),
        ]
