"""Atomic parquet for bounded operational tables."""

from collections.abc import Sequence
from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb


def write_table(path: Path, schema: str, rows: Sequence[tuple[object, ...]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=path.parent) as tmp:
        target = Path(tmp) / "records.partial"
        with duckdb.connect() as db:
            db.execute("CREATE TABLE records (" + schema + ")")
            if rows:
                # Bind whole columns in bounded blocks, including nullable columns.
                columns = ",".join("unnest(?)" for _ in rows[0])
                for begin in range(0, len(rows), 8192):
                    arrays = [
                        list(values) for values in zip(*rows[begin : begin + 8192], strict=True)
                    ]
                    db.execute("INSERT INTO records SELECT " + columns, arrays)
            db.table("records").write_parquet(str(target), compression="zstd")
        target.replace(path)


def read_table(path: Path) -> list[tuple[object, ...]]:
    with duckdb.connect() as db:
        return db.read_parquet(str(path), hive_partitioning=False).fetchall()
