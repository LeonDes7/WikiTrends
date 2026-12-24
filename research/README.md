# Phase 0 research evidence

Not production code. Kept so the claims in `DATA_SOURCES.md` can be checked.

| File | What it is |
|---|---|
| `scripts/scan_top_coverage.py` | Sequential scan of the daily top endpoint (one request every ~0.45 s) |
| `top_coverage_en.csv` | Scan output, 2015-07-01 → 2016-06-10 (346 days). Stopped early after HTTP 429s |
| `top_404_recheck.csv` | Slow re-check (up to 3 attempts, 3 s apart) of every day that returned 404 |

Collected 2026-12-24 from a residential connection. The User-Agent used a placeholder contact
because the project contact (decision D4) is not chosen yet; production code must not do this.
