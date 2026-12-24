"""Offline synthetic benchmark. Run from pipeline with python benchmarks/bench_warehouse.py."""

import os
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread

from wikitrends.cli import main
from wikitrends.ops.metrics import peak_rss_bytes


def sample(done: Event, peak: list[int]) -> None:
    if sys.platform != "win32":
        return
    import psutil  # noqa: PLC0415

    process = psutil.Process()
    while not done.wait(0.05):
        try:
            rss = sum(p.memory_info().rss for p in [process, *process.children(recursive=True)])
        except psutil.Error:
            continue
        peak[0] = max(peak[0], rss)


def benchmark() -> None:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from tests.fakes.warehouse import synthetic  # noqa: PLC0415

    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        lake = root / "lake"
        os.environ["WIKITRENDS_LAKE__ROOT"] = str(lake)
        synthetic(lake, 1000, 1096, benchmark=True)
        peak = [0]
        done = Event()
        monitor = Thread(target=sample, args=(done, peak))
        monitor.start()
        start = time.perf_counter()
        try:
            for args in [["transform"], ["validate"], ["export", "--out", str(root / "export")]]:
                if main(args):
                    raise RuntimeError(args)
        finally:
            elapsed = time.perf_counter() - start
            done.set()
            monitor.join()
        data = root / "export/data/v1"
        print(
            "duration_s", elapsed, "peak_rss_bytes", peak_rss_bytes(), "sampled_tree_rss", peak[0]
        )
        print(
            "index",
            (data / "index.json").stat().st_size,
            "max_topic",
            max(p.stat().st_size for p in (data / "topics").glob("*.json")),
            "total",
            sum(p.stat().st_size for p in data.rglob("*.json")),
        )


if __name__ == "__main__":
    benchmark()
