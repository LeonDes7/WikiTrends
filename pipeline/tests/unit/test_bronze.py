import gzip

import pytest
from pydantic import ValidationError

from wikitrends.bronze.index import BronzeIndex
from wikitrends.bronze.writer import BronzeWriter
from wikitrends.config import IngestSettings
from wikitrends.errors import StorageError
from wikitrends.lake.local import LocalLake
from wikitrends.runctx import new_run_id, utcnow
from wikitrends.sources.contracts import SourceRecord


def test_writer(lake: LocalLake) -> None:
    with pytest.raises(ValidationError):
        IngestSettings(batch_max_records=0)
    run = new_run_id()
    w = BronzeWriter(lake, run, IngestSettings(batch_max_records=2))
    r = SourceRecord(
        source="top_api",
        logical_key="a",
        project="en.wikipedia",
        url="https://wikimedia.org",
        status=200,
        outcome="stored",
        requested_at=utcnow(),
        attempts=1,
        latency_ms=1,
        run_id=run,
        body={"raw": "原"},
    )
    for key in "abc":
        w.add(r.model_copy(update={"logical_key": key}))
    w.add(r.model_copy(update={"outcome": "contract_violation"}))
    written = w.flush()
    assert len(written) == 4
    assert w.flush() == []
    assert any(k.startswith("bronze/rejected/") for k in written)
    idx = BronzeIndex(lake)
    assert all(idx.has(r.source, r.project, k) for k in "abc")
    assert not idx.has(r.source, r.project, "x")
    assert len(gzip.decompress(lake.read_bytes(written[0])).splitlines()) == 2
    w.new = {str(i) for i in range(200)}
    w.add(r)
    with pytest.raises(StorageError):
        w.flush()


def test_extract_rollback(lake: LocalLake) -> None:
    from wikitrends.sources.contracts import DumpProvenance

    run = new_run_id()
    day = utcnow().date()
    path = lake.root.parent / "input"
    writer = BronzeWriter(lake, run, IngestSettings())
    provenance = DumpProvenance(
        url="https://example.org",
        bytes=1,
        sha256="0" * 64,
        last_modified=None,
        content_length=1,
        parser_version="1",
        run_id=run,
        rows_project_total=1,
        rows_malformed=0,
        rows_bad_utf8=0,
        rows_hourly_mismatch=0,
        views_user_total=1,
    )
    with pytest.raises(FileNotFoundError):
        writer.write_extract("en.wikipedia", day, path, provenance)
    assert not list(lake.iter_keys())
    path.write_bytes(b"old")
    writer.write_extract("en.wikipedia", day, path, provenance)
    extract, meta = writer.flush()
    path.unlink()
    with pytest.raises(FileNotFoundError):
        writer.write_extract("en.wikipedia", day, path, provenance.model_copy(update={"bytes": 2}))
    assert lake.read_bytes(extract) == b"old"
    assert lake.read_bytes(meta) == provenance.model_dump_json().encode()


def test_global_restart(lake: LocalLake) -> None:
    from wikitrends.bronze.index import IndexRow

    run = new_run_id()
    r = SourceRecord(
        source="wikidata",
        project=None,
        logical_key="a",
        url="https://example.org",
        status=200,
        outcome="stored",
        requested_at=utcnow(),
        attempts=1,
        latency_ms=0,
        run_id=run,
        body={},
    )
    for i in range(2):
        w = BronzeWriter(lake, run, IngestSettings())
        w.add(r.model_copy(update={"logical_key": str(i)}))
        w.flush()
    assert len(list(lake.iter_keys("bronze/wikidata/"))) == 2
    w.index.update([IndexRow("wikidata", None, "0", "failed", "bad", 1, run, utcnow())])
    assert w.index.has("wikidata", None, "0")
    with pytest.raises(ValueError, match="credentials"):
        SourceRecord.model_validate({**r.model_dump(), "url": "https://user@example.org"})
    with pytest.raises(ValueError, match="null body"):
        SourceRecord.model_validate({**r.model_dump(), "outcome": "no_data"})
