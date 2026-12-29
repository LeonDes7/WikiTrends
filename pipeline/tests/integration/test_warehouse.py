import gzip
from datetime import timedelta
from pathlib import Path
from shutil import copyfile

import pytest

from tests.fakes.warehouse import synthetic
from tests.property.test_export import read_export
from wikitrends.cli import main
from wikitrends.config import Settings
from wikitrends.errors import DataQualityError
from wikitrends.export import contracts as c
from wikitrends.export import writer
from wikitrends.ingest.seeding import SCHEMA
from wikitrends.lake.local import LocalLake
from wikitrends.lake.table import read_table, write_table
from wikitrends.ops.metrics import RunRecorder
from wikitrends.quality.gate import gate
from wikitrends.runctx import new_run_id, utcnow
from wikitrends.sources.contracts import SourceRecord
from wikitrends.warehouse.build import promote


def test_schema_fingerprints() -> None:
    for name, model in c.FILES.items():
        assert (c.SCHEMAS / f"{name}.schema.json").read_text(encoding="utf8") == c.schema(model)


def test_input_failures() -> None:
    root = Settings().lake_root
    assert main(["transform"]) == 2
    synthetic(root)
    batch = next(root.rglob("batch=*"))
    batch.write_bytes(b"broken")
    assert main(["transform"]) == 5
    batch.write_bytes(gzip.compress(b"{}"))
    assert main(["transform"]) == 5
    assert not any((root / ".staging").iterdir())
    assert not (root / "silver").exists()


def test_rename_rollback(tmp_path: Path) -> None:
    source, target = tmp_path / "new", tmp_path / "prev"
    source.write_bytes(b"new")
    target.write_bytes(b"old")
    with pytest.raises(OSError):
        promote([(source, target), (tmp_path / "missing", tmp_path / "other")])
    assert target.read_bytes() == b"old"


def partial_fixture(root: Path) -> None:
    synthetic(root)
    batch = next(root.rglob("batch=*"))
    records = [
        SourceRecord.model_validate_json(x)
        for x in gzip.decompress(batch.read_bytes()).splitlines()
    ]
    # Partial yesterday: one missing primary out of five. A former title alone cannot fill it.
    records[0].body["items"].pop()
    batch.write_bytes(gzip.compress(b"\n".join(r.model_dump_json().encode() for r in records[1:])))
    month = batch.with_name("month=test.ndjson.gz")
    month.write_bytes(gzip.compress(records[0].model_dump_json().encode()))


@pytest.mark.dbt
def test_pipeline(monkeypatch: pytest.MonkeyPatch) -> None:
    Path("config").mkdir()
    copyfile(c.SCHEMAS.parent / "config/categories.yaml", "config/categories.yaml")
    settings = Settings()
    root = settings.lake_root
    partial_fixture(root)
    assert main(["transform"]) == 0
    before = list(root.rglob("run=*.parquet"))
    assert main(["validate"]) == 0
    assert list(root.rglob("run=*.parquet")) == before
    assert main(["export"]) == 0
    out = Path(".export/data/v1")
    files = read_export(out)
    index = c.Index.model_validate_json(files["index.json"])
    assert index.as_of == utcnow().date() - timedelta(days=2)
    assert index.topics[0].stats.latest_views == 300
    assert index.topics[1].stats.rank_all == 2
    assert index.topics[3].stats.pct_7d is None
    assert index.topics[3].stats.delta_7d == 0
    assert index.topics[4].stats.pct_yoy == 0
    assert len(c.Topic.model_validate_json(files["topics/synthetic-3.json"]).daily.views) == 299
    assert c.Topic.model_validate_json(files["topics/synthetic-2.json"]).daily.views[20] is None
    with pytest.raises(DataQualityError, match="fresh"):
        gate(settings, root, reference_date=index.as_of + timedelta(days=4))
    with RunRecorder(LocalLake(root), new_run_id(), "transform", "fixture") as rec:
        rec.incr("tracked_topics", 6)
        rec.incr("silver_rows", 2298)
    assert main(["validate"]) == 4
    assert main(["validate", "--allow-shrink"]) == 0
    with RunRecorder(LocalLake(root), new_run_id(), "transform", "fixture") as rec:
        rec.incr("tracked_topics", 5)
        rec.incr("silver_rows", 3000)
    assert main(["validate"]) == 4
    assert main(["transform", "--allow-shrink"]) == 0
    assert main(["export"]) == 0
    replay = read_export(out)
    assert all(files[k] == v for k, v in replay.items() if k != "meta/freshness.json")

    def broken(*args: object) -> None:
        raise ValueError("contract error")

    monkeypatch.setattr(writer, "save", broken)
    assert main(["export"]) == 4
    seed = next(root.rglob("candidates.parquet"))
    rows = read_table(seed)
    rows[1][7].append("Synthetic_1")
    write_table(seed, SCHEMA, rows)
    saved = {
        p: p.read_bytes() for layer in ("gold", "silver", "state") for p in (root / layer).glob("*")
    }
    assert main(["transform", "--allow-shrink"]) == 4
    assert all(p.read_bytes() == data for p, data in saved.items())
    assert read_export(out) == replay
    assert not any((root / ".staging").iterdir())
