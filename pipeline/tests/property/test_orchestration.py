import gzip
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from hypothesis import given, settings
from hypothesis import strategies as st

from wikitrends.bronze.writer import BronzeWriter
from wikitrends.config import IngestSettings
from wikitrends.ingest.plan import target_dates
from wikitrends.lake.local import LocalLake
from wikitrends.runctx import utcnow
from wikitrends.sources.contracts import SourceRecord

DAY = date(2020, 1, 1)
PROJECT = "en.wikipedia"


@settings(max_examples=100)
@given(
    st.lists(st.sampled_from(["failed", "fallback", "ingested", "missing"]), max_size=60),
    st.integers(1, 14),
)
def test_property_13_dates(states: list[str], cap: int) -> None:
    days = [DAY + timedelta(days=i) for i in range(len(states) + 1)]
    old = {day: status for day, status in zip(days, states, strict=False) if status != "missing"}
    expected = [
        day for day in days if day >= min(old, default=days[-1]) and old.get(day) != "ingested"
    ]
    assert target_dates(old, days[-1], cap) == expected[:cap]


def record(key: str, run: str) -> SourceRecord:
    return SourceRecord(
        source="top_api",
        project=PROJECT,
        logical_key=key,
        status=200,
        url="test",
        outcome="stored",
        requested_at=utcnow(),
        attempts=1,
        latency_ms=1,
        run_id=run,
        body={"key": key},
    )


@settings(max_examples=100, deadline=None)
@given(st.integers(1, 6), st.integers(1, 4), st.integers(0, 6))
def test_property_12_restart(count: int, size: int, crash: int) -> None:
    with TemporaryDirectory() as folder:
        lake = LocalLake(Path(folder))
        cfg = IngestSettings(batch_max_records=size)
        first = BronzeWriter(lake, "first", cfg)
        for i in range(min(crash, count)):
            first.add(record(str(i), "first"))
        second = BronzeWriter(lake, "second", cfg)
        for i in range(count):
            if not second.index.has("top_api", PROJECT, str(i)):
                second.add(record(str(i), "second"))
        for prefix in second.pending:
            second._roll(prefix)
        found = []
        for key in lake.iter_keys("bronze/top_api/"):
            lines = gzip.decompress(lake.read_bytes(key)).splitlines()
            assert len(lines) <= size
            found.extend(SourceRecord.model_validate_json(line).logical_key for line in lines)
        assert sorted(found) == [str(i) for i in range(count)]


@settings(max_examples=100, deadline=None)
@given(st.lists(st.integers(0, 1000), min_size=1, max_size=7))
def test_property_15_compaction(values: list[int]) -> None:
    from wikitrends.bronze.index import BronzeIndex
    from wikitrends.ingest.compact import merge_batches

    with TemporaryDirectory() as folder:
        lake = LocalLake(Path(folder))
        run = "20200101T000000Z-aaaaaa"
        writer = BronzeWriter(lake, run, IngestSettings(batch_max_records=1))
        for i, value in enumerate(values):
            writer.add(record(f"{i}-{value}", run))
        target = "bronze/top_api/project=en.wikipedia/month=2020-01.ndjson.gz"
        index = writer.index
        assert isinstance(index, BronzeIndex)
        merge_batches(lake, writer.written, target, index)
        rows = gzip.decompress(lake.read_bytes(target)).splitlines()
        assert len(rows) == len(values)
        for i, value in enumerate(values):
            key = f"{i}-{value}"
            row = index.lookup("top_api", PROJECT, key)
            assert row and row.object_key == target
            assert SourceRecord.model_validate_json(rows[row.line - 1]).logical_key == key
