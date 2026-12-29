"""Merge closed months before pruning inputs. Preserve one-based bronze line numbers."""

import gzip
import re
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb

from wikitrends.bronze.index import BronzeIndex, IndexRow
from wikitrends.errors import ConfigError
from wikitrends.lake.local import LocalLake
from wikitrends.sources.contracts import SourceRecord


def month_for(key: str) -> str | None:
    m = re.search(r"/(?:run|batch)=(\d{4})(\d{2})\d{2}T", key)
    return f"{m[1]}-{m[2]}" if m else None


def expired(key: str, today: date, retention: int) -> bool:
    if key.startswith("bronze/rejected/"):
        match = re.search(r"/run=(\d{8})T", key)
        return bool(match and date.fromisoformat(match[1]) < today - timedelta(days=30))
    if (
        key.startswith("bronze/dump_daily/")
        and "/date=" in key
        and not key.endswith("/_source.json")
    ):
        return date.fromisoformat(key.split("/date=")[1][:10]) < today - timedelta(days=retention)
    return False


def merge_batches(lake: LocalLake, keys: list[str], target: str, index: BronzeIndex) -> None:
    path = lake.path(target)
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=path.parent) as tmp:
        out = Path(tmp) / "merged.partial"
        line = 0
        with (
            out.open("wb") as raw,
            gzip.GzipFile(filename="", fileobj=raw, mode="wb", mtime=0) as dest,
        ):
            for key in keys:
                with gzip.open(lake.path(key), "rb") as stream:
                    for n, data in enumerate(stream, 1):
                        record = SourceRecord.model_validate_json(data)
                        dest.write(data.rstrip(b"\n") + b"\n")
                        line += 1
                        previous = index.lookup(record.source, record.project, record.logical_key)
                        if previous and (previous.object_key, previous.line) == (key, n):
                            index.update(
                                [
                                    IndexRow(
                                        record.source,
                                        record.project,
                                        record.logical_key,
                                        record.outcome,
                                        target,
                                        line,
                                        record.run_id,
                                        previous.stored_at,
                                    )
                                ]
                            )
        out.replace(path)


def merge_ops(lake: LocalLake, keys: list[str], target: str) -> None:
    path = lake.path(target)
    with TemporaryDirectory(dir=path.parent) as tmp:
        dest = Path(tmp) / "merged.partial"
        with duckdb.connect() as db:
            db.read_parquet(
                [str(lake.path(k)) for k in keys], hive_partitioning=False, union_by_name=True
            ).write_parquet(str(dest), compression="zstd")
        dest.replace(path)


def compact(lake: LocalLake, today: date, retention: int, month: str | None = None) -> set[str]:
    if month and (not re.fullmatch(r"\d{4}-\d{2}", month) or month >= today.strftime("%Y-%m")):
        raise ConfigError("expected a closed YYYY-MM month")
    groups: dict[str, list[str]] = defaultdict(list)
    deleted = set()
    for key in lake.iter_keys():
        if expired(key, today, retention):
            deleted.add(key)
            continue
        value = month_for(key)
        if not value or value >= today.strftime("%Y-%m") or (month and value != month):
            continue
        if key.startswith("ops/") and key.endswith(".parquet"):
            suffix = ".parquet"
        elif (
            key.startswith("bronze/")
            and "/batch=" in key
            and not key.startswith("bronze/rejected/")
        ):
            suffix = ".ndjson.gz"
        else:
            continue
        groups[key.rsplit("/", 1)[0] + "/month=" + value + suffix].append(key)
    index = BronzeIndex(lake)
    for target, keys in groups.items():
        inputs = ([target] if lake.exists(target) else []) + keys
        if target.endswith(".parquet"):
            merge_ops(lake, inputs, target)
        else:
            merge_batches(lake, inputs, target, index)
        deleted.update(keys)
    index.save()
    for key in deleted:
        lake.path(key).unlink()
    return deleted
