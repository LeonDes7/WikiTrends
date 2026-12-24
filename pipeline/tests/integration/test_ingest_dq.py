from datetime import date
from pathlib import Path

import pytest
from pydantic import ValidationError

from wikitrends.bronze.writer import BronzeWriter
from wikitrends.config import IngestSettings
from wikitrends.ingest.validate import accept, anomalies, validate
from wikitrends.lake.local import LocalLake
from wikitrends.sources.contracts import DumpProvenance, ExtractRow

DAY = date(2020, 1, 1)
P = "en.wikipedia"
META = DumpProvenance(
    url="test",
    bytes=1,
    sha256="0" * 64,
    last_modified=None,
    content_length=1,
    parser_version="1",
    run_id="r",
    rows_project_total=1000,
    rows_malformed=0,
    rows_bad_utf8=0,
    rows_hourly_mismatch=0,
    views_user_total=1000,
)
ROW = ExtractRow(
    project=P,
    date=DAY,
    title_raw="X",
    title_key="X",
    page_id=None,
    access_method="desktop",
    daily_total=200,
    hourly=[200] + [0] * 23,
    selected_by="tracked",
    rank_all_access=None,
    main_namespace=True,
)


def test_dq(lake: LocalLake, tmp_path: Path) -> None:
    for cfg in [
        {"volume_tolerance": -1},
        {"single_title_share_flag": 2},
        {"totals_confirmed": "bad"},
    ]:
        with pytest.raises(ValidationError):
            IngestSettings.model_validate(cfg)
    f = tmp_path / "test.yaml"
    assert not anomalies(f)
    f.write_text("anomalies: [{project: en.wikipedia, date: 2020-01-01}]", encoding="utf-8")
    assert (P, DAY) in anomalies(f)
    settings = IngestSettings()
    writer = BronzeWriter(lake, "r", settings)
    path = tmp_path / "p"
    path.write_bytes(b"accepted")
    good = validate([ROW], META, P, DAY, settings=settings, aggregate=800, prior=[META] * 6)
    assert [r.check for r in good if not r.passed] == ["aggregate", "spike"]
    assert accept(writer, P, DAY, path, META, results=good)
    path.write_bytes(b"bad")
    for field in ["rows_malformed", "rows_bad_utf8", "rows_hourly_mismatch"]:
        meta = META.model_copy(update={field: 2})
        bad = validate([ROW], meta, P, DAY, settings=settings)
        assert not accept(writer, P, DAY, path, meta, results=bad)
    assert (
        lake.read_bytes(f"bronze/dump_daily/project={P}/date={DAY}/extract.parquet") == b"accepted"
    )
    assert list(lake.iter_keys("bronze/rejected/"))
    for known in [True, False]:
        results = validate(
            [],
            META,
            P,
            DAY,
            settings=settings,
            prior=[META.model_copy(update={"views_user_total": 5})] * 7,
            known=known,
        )
        assert all(r.passed for r in results) == known
    for day in [date(2000, 1, 1), date(2020, 1, 2)]:
        assert not validate([ROW], META, P, day, settings=settings)[1].passed
    results = validate(
        [], META, P, DAY, settings=IngestSettings(totals_confirmed=True), aggregate=10
    )
    assert not results[-1].passed and results[-1].severity == "error"
