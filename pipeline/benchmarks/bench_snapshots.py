"""Benchmark snapshot publish/restore on the local backend with synthetic, random-content files.

Measures hashing/copy throughput and dedup behaviour of the snapshot store itself (no network).
The input is random bytes generated for the benchmark, not pipeline data.

    uv run python benchmarks/bench_snapshots.py --files 200 --mib-per-file 1
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import sys
import tempfile
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

from wikitrends.lake.local import LocalLake
from wikitrends.ops.metrics import peak_rss_bytes
from wikitrends.runctx import new_run_id
from wikitrends.snapshots.local_backend import LocalSnapshotBackend
from wikitrends.snapshots.store import SnapshotStore


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--files", type=int, default=200)
    ap.add_argument("--mib-per-file", type=float, default=1.0)
    ap.add_argument("--changed", type=int, default=10, help="files rewritten before 2nd publish")
    args = ap.parse_args()

    size = int(args.mib_per_file * 1024 * 1024)
    now = [datetime(2026, 12, 24, tzinfo=UTC)]

    def clock() -> datetime:
        now[0] += timedelta(seconds=1)
        return now[0]

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        lake = LocalLake(root / "lake")
        for i in range(args.files):
            lake.write_bytes(f"silver/t/month={i:04d}/data.parquet", os.urandom(size))
        store = SnapshotStore(LocalSnapshotBackend(root / "snaps"), clock=clock)

        t0 = time.perf_counter()
        first = store.publish(lake, run_id=new_run_id(), git_sha="bench")
        t_first = time.perf_counter() - t0

        for i in range(args.changed):
            lake.write_bytes(f"silver/t/month={i:04d}/data.parquet", os.urandom(size))
        t0 = time.perf_counter()
        second = store.publish(lake, run_id=new_run_id(), git_sha="bench")
        t_second = time.perf_counter() - t0

        target = LocalLake(root / "restored")
        t0 = time.perf_counter()
        restored = store.restore(target)
        t_restore = time.perf_counter() - t0
        t0 = time.perf_counter()
        noop = store.restore(target)
        t_noop = time.perf_counter() - t0

    total_mib = first.bytes_total / 1048576
    print(
        json.dumps(
            {
                "measured_at": datetime.now(UTC).isoformat(timespec="seconds"),
                "platform": f"{platform.system()} {platform.machine()}",
                "python": sys.version.split()[0],
                "input": {"files": args.files, "mib_total": round(total_mib, 1), "random": True},
                "publish_full": {
                    "seconds": round(t_first, 2),
                    "mib_per_s": round(total_mib / t_first, 1),
                    "blobs_uploaded": first.blobs_uploaded,
                },
                "publish_incremental": {
                    "seconds": round(t_second, 2),
                    "blobs_uploaded": second.blobs_uploaded,
                    "blobs_reused": second.blobs_reused,
                    "mib_uploaded": round(second.bytes_uploaded / 1048576, 1),
                },
                "restore_full": {
                    "seconds": round(t_restore, 2),
                    "mib_per_s": round(total_mib / t_restore, 1),
                    "files": restored.files_restored,
                },
                "restore_noop": {"seconds": round(t_noop, 2), "files_skipped": noop.files_skipped},
                "peak_rss_mib": round((peak_rss_bytes() or 0) / 1048576, 1),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
