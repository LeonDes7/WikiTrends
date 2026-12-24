# Spec 02 — Wikimedia Ingestion: Tasks

- [ ] 1. Verify source hypotheses (research spike, ≤ 1 day)
  - [ ] 1.1 Download one full daily `-user` dump; count `en.wikipedia` rows; measure end-to-end time
  - [ ] 1.2 Run the five hypothesis checks in design.md; record results in DATA_SOURCES.md
  - [ ] 1.3 Update this spec and Spec 03 if any hypothesis fails
  - _Requirements: 3.3, 5.2, 5.3; Completion criteria_

- [x] 2. HTTP client
  - [x] 2.1 Token-bucket limiter with injectable clock, global slowdown state; unit tests
  - [x] 2.2 Retry policy table and backoff with jitter; `Retry-After` parsing; unit tests
  - [x] 2.3 Client with UA, budget, plain-text error handling; respx tests for 200/404/429/503
  - [x] 2.4 Immutable-key disk cache; tests
  - _Requirements: 1.1–1.8_

- [ ] 3. Ops tables
  - [ ] 3.1 Request log writer (one Parquet per run)
  - [ ] 3.2 Gap ledger with retry schedule and `persistent` state; tests
  - _Requirements: 2.1, 2.2, 4.2–4.4_

- [ ] 4. Per-article connector + bronze writer
  - [ ] 4.1 Title encoding helper with property tests (round-trip, special characters)
  - [ ] 4.2 Connector full-history and range modes; 404 → `no_data`
  - [ ] 4.3 Bronze NDJSON.gz writer keyed by logical key; skip-if-present
  - _Requirements: 3.1–3.4, 2.2_

- [ ] 5. Top connector
  - [ ] 5.1 Connector + gap ledger integration; tests with fixtures including flapping 404
  - _Requirements: 4.1–4.4_

- [ ] 6. Daily dump connector
  - [ ] 6.1 Streaming reader and parser (both row shapes); synthetic bz2 fixtures
  - [ ] 6.2 Project filter, access aggregation, tracked-title and top-N selection
  - [ ] 6.3 `_source.json` provenance; `not_available` handling; integrity checks
  - [ ] 6.4 Benchmark on one real file; record in `docs/benchmarks/`
  - _Requirements: 5.1–5.6_

- [ ] 6b. Reconciliation study (owner requirement A) — gate for using dumps as the daily source
  - [ ] 6b.1 Stratified sample definition and script (`pipeline/benchmarks/reconcile_dump_api.py`)
  - [ ] 6b.2 Run on real data; write `docs/benchmarks/dump-api-reconciliation.md`
  - [ ] 6b.3 Document reconciliation strategy for any systematic difference; owner sign-off
  - _Requirements: 9.1–9.5_

- [ ] 7. Metadata and topic seeding
  - [ ] 7.1 Action API connector: resolve batch, list redirects with continuation
  - [ ] 7.2 Wikidata `wbgetentities` connector
  - [ ] 7.3 Draft `config/categories.yaml` class mappings for all 14 categories — **owner review**
  - [ ] 7.4 WDQS seeding command; merge with discovery and `config/topics/*.yaml`
  - _Requirements: 6.1–6.3, 7.1–7.4_

- [ ] 8. Orchestration
  - [ ] 8.1 `backfill` command with chunking and wall-clock stop
  - [ ] 8.2 `ingest daily` with target-date detection, dump-first, api_fallback
  - [ ] 8.3 Crash-resume integration test
  - _Requirements: 8.1–8.3_

- [ ] 9. Real-data runs
  - [ ] 9.1 Seed ~2,000 topics; owner spot-checks 20 per category
  - [ ] 9.2 Backfill per-article history (primary titles, then material redirects)
  - [ ] 9.3 Backfill top-list history 2015-07-01 → today; publish gap summary
  - _Requirements: Completion criteria_
