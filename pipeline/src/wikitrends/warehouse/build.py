"""Build and test in an isolated process so Windows releases all dbt file handles."""

import json
import os
import shutil
import subprocess
import sys
from contextlib import ExitStack
from pathlib import Path

import duckdb

from wikitrends.config import Settings
from wikitrends.errors import DataQualityError
from wikitrends.ops.metrics import incr
from wikitrends.quality.gate import TABLES, gate
from wikitrends.runctx import is_run_id
from wikitrends.warehouse.inputs import SLUGS, prepare

PROJECT = Path(__file__).resolve().parents[4] / "warehouse"


def promote(pairs: list[tuple[Path, Path]]) -> None:
    """Same-volume renames with reverse-order rollback under the single-writer rule."""
    with ExitStack() as rollback:
        for source, target in pairs:
            target.parent.mkdir(parents=True, exist_ok=True)
            backup = source.with_name(source.name + ".old")
            if target.exists():
                target.rename(backup)
                rollback.callback(backup.rename, target)
            source.rename(target)
            rollback.callback(target.rename, source)
        rollback.pop_all()


def build(stage: Path) -> None:
    database = stage / "analytics.duckdb"
    project = stage / "project"
    shutil.copytree(
        PROJECT, project, ignore=shutil.ignore_patterns("target", "logs", "dbt_packages")
    )
    env = dict(
        os.environ,
        WIKITRENDS_DUCKDB_PATH=database.as_posix(),
        DBT_SEND_ANONYMOUS_USAGE_STATS="false",
        DBT_USE_COLORS="false",
    )
    variables = json.dumps({"analytics": True, "inputs": stage.as_posix().replace("'", "''")})
    for action in ("run", "test"):
        result = subprocess.run(  # noqa: S603
            [
                sys.executable,
                "-m",
                "dbt.cli.main",
                action,
                "--profiles-dir",
                ".",
                "--select",
                "tag:analytics",
                "--vars",
                variables,
            ],
            cwd=project,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            check=False,
        )
        output = result.stdout.decode(errors="replace")
        if result.returncode:
            raise DataQualityError(output[-3500:])
        print(output.splitlines()[-1], file=sys.stderr)
    with duckdb.connect(str(database), read_only=True) as db:
        for path, keys in TABLES.items():
            if path.startswith("state/"):
                continue
            dest = stage / (path + ".parquet")
            dest.parent.mkdir(exist_ok=True)
            model = "stg_pageviews" if path.startswith("silver/") else dest.stem
            db.table("main." + model).order(",".join(keys)).write_parquet(
                str(dest), compression="zstd"
            )


def transform(settings: Settings, run_id: str, *, allow_shrink: bool = False) -> dict[str, int]:
    if not is_run_id(run_id):
        raise ValueError("invalid run id")
    root = settings.lake_root
    staging = root / ".staging"
    staging.mkdir(parents=True, exist_ok=True)
    stage = staging / run_id
    stage.mkdir()
    try:
        prepare(settings, stage)
        build(stage)
        _, counts = gate(settings, stage, allow_shrink=allow_shrink)
        for key, value in counts.items():
            incr(key, value)
        promote([(stage / k, root / k) for k in ("silver", "gold", SLUGS)])
    except (OSError, duckdb.Error) as exc:
        raise DataQualityError(str(exc)) from exc
    finally:
        shutil.rmtree(stage)
    return counts
