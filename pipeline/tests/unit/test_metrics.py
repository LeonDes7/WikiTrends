from __future__ import annotations

import duckdb
import pytest

from wikitrends.errors import UpstreamError
from wikitrends.lake.local import LocalLake
from wikitrends.ops.metrics import RunRecorder, incr, peak_rss_bytes, run_key


def read(lake: LocalLake, run_id: str) -> dict[str, object]:
    path = lake.path(run_key(run_id)).as_posix()
    con = duckdb.connect()
    try:
        cur = con.execute(f"select * from read_parquet('{path}')")
        row = cur.fetchone()
        assert row is not None and cur.description is not None
        return dict(zip([d[0] for d in cur.description], row, strict=True))
    finally:
        con.close()


def test_successful_run_is_recorded_with_counters(lake: LocalLake) -> None:
    with RunRecorder(lake, "20261224T070000Z-abcdef", "snapshot.publish", "sha1") as rec:
        incr("http_requests", 3)
        incr("http_requests")
        rec.incr("bytes_downloaded", 1024)
    rec_row = read(lake, "20261224T070000Z-abcdef")
    assert rec_row["status"] == "success" and rec_row["exit_code"] == 0
    assert rec_row["counters"] == {"bytes_downloaded": 1024, "http_requests": 4}
    assert rec_row["git_sha"] == "sha1"
    assert isinstance(rec_row["duration_s"], float) and rec_row["duration_s"] >= 0
    peak = rec_row["peak_rss_bytes"]
    assert isinstance(peak, int) and peak > 10 * 1024 * 1024  # a Python process uses > 10 MB


def test_failed_run_records_error_and_exit_code(lake: LocalLake) -> None:
    with pytest.raises(UpstreamError), RunRecorder(lake, "20261224T070000Z-000001", "x", "s"):
        raise UpstreamError("wikimedia down")
    row = read(lake, "20261224T070000Z-000001")
    assert row["status"] == "failed"
    assert row["exit_code"] == 3
    assert row["error_class"] == "UpstreamError"


def test_incr_outside_a_run_is_a_noop() -> None:
    incr("anything", 5)  # must not raise


def test_peak_rss_is_available() -> None:
    value = peak_rss_bytes()
    assert value is not None and value > 0
