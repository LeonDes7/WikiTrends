"""dbt integration: real run records -> dbt build -> queryable models; bad data fails tests."""

from __future__ import annotations

import shutil
from pathlib import Path

import duckdb
import pytest

from wikitrends.lake.local import LocalLake
from wikitrends.ops.metrics import RunRecorder, incr

WAREHOUSE = Path(__file__).resolve().parents[3] / "warehouse"

pytestmark = [pytest.mark.dbt, pytest.mark.slow]


def dbt_build(
    tmp_path: Path, lake_root: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[bool, Path]:
    from dbt.cli.main import dbtRunner

    project = tmp_path / "warehouse"
    shutil.copytree(
        WAREHOUSE, project, ignore=shutil.ignore_patterns("target", "logs", "dbt_packages")
    )
    db = tmp_path / "wikitrends.duckdb"
    monkeypatch.setenv("WIKITRENDS_LAKE_ROOT", lake_root.as_posix())
    monkeypatch.setenv("WIKITRENDS_DUCKDB_PATH", db.as_posix())
    monkeypatch.setenv("DBT_SEND_ANONYMOUS_USAGE_STATS", "false")
    result = dbtRunner().invoke(
        [
            "build",
            "--project-dir",
            str(project),
            "--profiles-dir",
            str(project),
            "--target-path",
            str(tmp_path / "target"),
            "--log-path",
            str(tmp_path / "logs"),
            "--quiet",
        ]
    )
    return bool(result.success), db


def test_dbt_build_over_real_run_records(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    lake = LocalLake(tmp_path / "lake")
    with RunRecorder(lake, "20261224T070000Z-aaaaaa", "snapshot.publish", "sha"):
        incr("bytes_uploaded", 2048)
        incr("snapshot_files_total", 3)
    with RunRecorder(lake, "20261224T080000Z-bbbbbb", "snapshot.restore", "sha"):
        incr("bytes_downloaded", 2048)

    ok, db = dbt_build(tmp_path, lake.root, monkeypatch)
    assert ok
    con = duckdb.connect(str(db))  # dbt keeps the file open in-process; same config required
    try:
        runs = con.execute("select count(*) from main_staging.stg_ops__runs").fetchone()
        counters = con.execute(
            "select counter, value from main_marts.fct_ops__run_counters order by run_id, counter"
        ).fetchall()
    finally:
        con.close()
    assert runs == (2,)
    assert counters == [
        ("bytes_uploaded", 2048),
        ("snapshot_files_total", 3),
        ("bytes_downloaded", 2048),
    ]


def test_duplicate_run_ids_fail_the_build(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    lake = LocalLake(tmp_path / "lake")
    with RunRecorder(lake, "20261224T070000Z-aaaaaa", "x", "sha"):
        pass
    original = lake.path("ops/runs/run=20261224T070000Z-aaaaaa.parquet")
    shutil.copy(original, original.with_name("run=copy.parquet"))  # same run_id twice

    ok, _ = dbt_build(tmp_path, lake.root, monkeypatch)
    assert not ok
