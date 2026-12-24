"""Phase 0 research script: scan the daily top-1000 endpoint for coverage gaps.

Sequential requests (concurrency 1) with a fixed delay, well under the
documented 200 req/min limit for User-Agent-identified clients.

Usage:
    python research/scripts/scan_top_coverage.py 2015-07-01 2026-12-23 out.csv
"""

from __future__ import annotations

import csv
import json
import sys
import time
import urllib.error
import urllib.request
from datetime import date, timedelta

UA = "WikiTrends-Phase0/0.1 (research; https://github.com/) python-urllib"
BASE = "https://wikimedia.org/api/rest_v1/metrics/pageviews/top/en.wikipedia/all-access"
DELAY_S = 0.35


def fetch(d: date) -> tuple[int, int, int, float]:
    url = f"{BASE}/{d:%Y/%m/%d}"
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            body = resp.read()
            arts = json.loads(body)["items"][0]["articles"]
            return resp.status, len(arts), len(body), time.perf_counter() - t0
    except urllib.error.HTTPError as e:
        if e.code == 429:
            wait = float(e.headers.get("Retry-After", "10"))
            time.sleep(wait)
            return fetch(d)
        return e.code, 0, 0, time.perf_counter() - t0


def main() -> None:
    start, end, out = (
        date.fromisoformat(sys.argv[1]),
        date.fromisoformat(sys.argv[2]),
        sys.argv[3],
    )
    with open(out, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date", "status", "n_articles", "bytes", "latency_s"])
        d = start
        while d <= end:
            status, n, size, lat = fetch(d)
            w.writerow([d.isoformat(), status, n, size, f"{lat:.3f}"])
            f.flush()
            d += timedelta(days=1)
            time.sleep(DELAY_S)


if __name__ == "__main__":
    main()
