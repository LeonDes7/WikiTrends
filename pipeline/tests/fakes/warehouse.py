"""Synthetic histories only."""

import gzip
from datetime import timedelta
from pathlib import Path

from wikitrends.ingest.seeding import SCHEMA
from wikitrends.lake.table import write_table
from wikitrends.runctx import utcnow
from wikitrends.sources.contracts import SourceRecord


def synthetic(root: Path, n: int = 5, days: int = 400, *, benchmark: bool = False) -> None:
    now = utcnow()
    p = "en.wikipedia"
    end = now.date() - timedelta(days=1)
    start = end - timedelta(days=days - 1)
    seeds = []
    folder = root / "bronze/pageviews_api" / f"project={p}"
    folder.mkdir(parents=True, exist_ok=True)
    stamps = [(start + timedelta(days=i)).strftime("%Y%m%d00") for i in range(days)]
    with gzip.open(folder / "batch=test.ndjson.gz", "wb", compresslevel=1) as batch:
        for i in range(1, n + 1 + int(not benchmark)):
            title = f"Synthetic_{i}"
            if i <= n:
                former = [f"Synthetic_{n + 1}"] if i == 1 and not benchmark else []
                seeds.append((1, p, f"Q{i}", title, "science", "fixture", [], former, []))
            items = []
            for j, stamp in enumerate(stamps):
                if not benchmark and ((i == 2 and j == 20) or (i == 3 and j < 100)):
                    continue
                views = (i * 317 + j * 173) % 100000 if benchmark else (10 if i == 4 else 150)
                items.append(
                    {
                        "article": title,
                        "project": p,
                        "agent": "user",
                        "access": "all-access",
                        "granularity": "daily",
                        "timestamp": stamp,
                        "views": views,
                    }
                )
            r = SourceRecord(
                source="pageviews_api",
                project=p,
                url="https://example.org",
                logical_key=f"pageviews_api|{p}|user|{title}|{start:%Y%m%d}|{end:%Y%m%d}",
                status=200,
                outcome="stored",
                requested_at=now,
                attempts=1,
                latency_ms=1,
                run_id="fixture",
                body={"items": items},
            )
            batch.write(r.model_dump_json().encode() + b"\n")
    write_table(root / "bronze/seeds/run=test/candidates.parquet", SCHEMA, seeds)
