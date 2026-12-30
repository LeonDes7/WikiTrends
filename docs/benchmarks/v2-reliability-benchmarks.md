# Controlled Synthetic Benchmark — NOT Production Reliability SLA

Phase 4 ran nine scenarios once in **13.974717 s** of wall time. The
[harness](../../pipeline/benchmarks/bench_reliability.py) uses two synthetic
weeks of 900 rows per day, isolated temporary storage, fake HTTP responses
and an injected clock for deadlines and pacing. Wall times vary by machine.
For release measurements use the [offline metrics CLI](v2-offline-metrics.md).

From `pipeline/`, choose a fresh output directory for `reliability.json` and
`reliability.md`.

```sh
uv run --offline python benchmarks/bench_reliability.py --out ../.cache/reliability-run
```

| Scenario | Observed result |
| --- | --- |
| Duplicate execution | Equivalent output, 0 duplicate rows. An unchanged run created no release. A forced checkpoint (`force=True`) created a release with 0 new blob bytes. |
| Interruption | Resume took 0.915 s with 6 Top requests remaining. |
| Partial ingestion | Recovered 1 missing day in 0.892 s. The prior week was unchanged. |
| HTTP 429 and 5xx | 2 retries, 1 recovery and 26 pacing calls. **83.731 s of simulated waits** advanced the injected clock only. |
| Schema drift | 1 rejected day, 1 missing day. Prior boards remained intact. |
| Upload and verification failures | Each injected fault preserved the previous latest snapshot. |
| Optional reporting failure | 2 warnings. The critical handoff succeeded. |
| Full and incremental builds | Full wrote 917,221 blob bytes in 1.010 s. Incremental wrote 445,784 in 0.889 s and reused 12 files totaling 471,908 bytes. |
| Replay determinism | Equivalent Bronze, Silver, Gold boards and index after excluding `ops/telemetry_ledger.json`. |

The incremental byte sum was 445,784 + 471,908 = 917,692, or 471 bytes
above the full build. The cause was unverified. The two totals cannot serve
as the same denominator.

## Weekly rounding

For a mean of integer daily ranks rounded to two decimals, DuckDB
`round_even` and JavaScript `Math.round` after scaling agreed on all 28
remainder cases for 1–7 observations. At eight observations, 9/8 = 1.125
rounds to 1.12 and 1.13 respectively. A Monday–Sunday week permits at most seven.

## Phase 5 synthetic static build

The [isolated V2 build](../runbooks/frontend.md) used two weeks. Run
`node scripts/check-assets.mjs` from `web/` after building. The site totals
below refer to the ledger-backed build only.

| Measure | Observed | Limit |
| --- | ---: | ---: |
| Compact health JSON with ledger | 872 B | 65,536 B |
| Missing ledger | 429 B | 65,536 B |
| Corrupt ledger | 454 B | 65,536 B |
| Site | 3,904,644 B | 96 MiB |
| Files | 68 | 500 |
| CSP line | 500 characters | 2,000 characters |
