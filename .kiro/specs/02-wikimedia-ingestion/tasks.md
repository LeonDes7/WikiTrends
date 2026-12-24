# Implementation Plan — Spec 02: Wikimedia Ingestion

## Overview

Revision 2, 2026-12-24. Implements [requirements.md](requirements.md) per [design.md](design.md).
Implementer: Codex. Language: Python 3.12 (`pipeline/`), dbt untouched, workflows in
`.github/workflows/`.

Already done (commit `c69dc11`, keep and extend): `wikitrends.http` client with pacing, retry,
Retry-After, budget and cache, with tests in `pipeline/tests/unit/test_http.py`.

Rules for every task:

- No default test may touch the network. Add fakes under `pipeline/tests/fakes/`.
- Each task is done when `uv run ruff check src tests`, `uv run ruff format --check src tests`,
  `uv run mypy` and `uv run pytest` pass on Windows and Linux, and the listed deliverables exist.
- Property tests use Hypothesis with `@settings(max_examples=100)` or more, live in
  `pipeline/tests/property/`, and are named `test_property_<n>_<slug>` after design Property n.
- New config keys go in `config/pipeline.yaml` and the `Settings` model with validation and tests.
- Never record a measurement in docs that was not actually measured.

## Tasks

- [x] 1. Snapshot carry-forward (fixes review finding R2)
  - [x] 1.1 Add `carry_forward` and `delete_paths` to `SnapshotStore.publish`
    - Merge parent manifest entries absent locally; local files override; deleted paths removed; "unchanged" check uses the merged manifest; default behavior unchanged
    - Add `--carry-forward` and `--delete PATH` options to `wikitrends snapshot publish`
    - Deliverable: updated `snapshots/store.py`, `cli.py`; contract tests on both backends for partial restore → publish keeps unrestored files
    - _Requirements: 17.1, 17.2, 17.3_
  - [x] 1.2 Write property test for carry-forward manifest
    - **Property 16: Carry-forward manifest**
    - **Validates: Requirements 17.1, 17.2, 17.3**

- [x] 2. Wikimedia client upgrades
  - [x] 2.1 Rate_Groups instead of per-host limiters
    - `ingest.rate_groups` config; host → group by suffix; unknown host raises `ConfigError`; `wikimedia_dumps` group allows at most 2 concurrent downloads
    - Log `BudgetExhaustedError` as info `budget_exhausted` in `cli.main` (finding R7)
    - _Requirements: 1.2, 1.4, 1.5_
  - [x] 2.2 Write property test for Rate_Group pacing
    - **Property 1: Rate_Group pacing bound**
    - **Validates: Requirements 1.2, 1.4**
  - [x] 2.3 Add `head()` and streaming `download()` with Range resume
    - Write to temp file, SHA-256 while streaming, resume with `Range: bytes=n-` up to 3 times, verify byte count = `Content-Length`, return `Download` record
    - _Requirements: 1.8, 5.1, 5.4_
  - [x] 2.4 Write property test for resumed downloads
    - **Property 2: Resumed download round trip**
    - **Validates: Requirements 1.8**
  - [x] 2.5 Request log buffer, immutable-cache rule, `.cache/` ignore
    - Every attempt appends a `RequestLogRow` (fields in design "Ops tables"); `get()` takes `logical_key` and `source`
    - Cache only when the range ends before today − 2; never cache 404; cache root `.cache/http/`; add `.cache/` to `.gitignore` (finding R8)
    - _Requirements: 1.6, 2.1, 4.5_

- [x] 3. Titles and data contracts
  - [x] 3.1 Implement `sources/titles.py`
    - `title_key(project, raw, case_rule)`, `encode_path_title(raw)`, `is_main_namespace(title, namespaces)`
    - _Requirements: 3.1, 7.4_
  - [x] 3.2 Write property test for title encoding
    - **Property 3: Title encoding round trip**
    - **Validates: Requirements 3.1**
  - [x] 3.3 Write property test for title_key idempotence
    - **Property 10: title_key idempotence**
    - **Validates: Requirements 7.4**
  - [x] 3.4 Pydantic contracts and payload validators
    - Models for per-article, top, aggregate, Action API query, siteinfo, wbgetentities payloads and for the bronze API record, extract row and `_source.json` (design "Data Models"); unknown fields allowed and counted
    - Validators for Req. 3.5, 14.4, 14.5; schema fingerprint test per bronze dataset (`tests/contracts/test_fingerprints.py` with committed expected fingerprints)
    - _Requirements: 3.2, 3.5, 11.4, 11.5, 14.4, 14.5_
  - [x] 3.5 Write property test for contract validation
    - **Property 4: Contract validation rejects every mutated payload**
    - **Validates: Requirements 3.5, 14.4, 14.5**

- [x] 4. Bronze writer, index and ops tables
  - [x] 4.1 Implement `bronze/writer.py` and `bronze/index.py`
    - Batches ≤ `batch_max_records` under the design layout; atomic extract replace; index Parquet rewritten atomically; `has()` for skip logic; ≤ 200 new files per run enforced
    - _Requirements: 2.2, 11.1, 11.2, 11.3, 11.6, 11.7_
  - [x] 4.2 Implement ops writers: `ops/request_log.py`, `ops/gap_ledger.py`, `ops/dq_results.py`
    - One Parquet per run under `ops/<table>/run=<run_id>.parquet`; gap state as a pure fold; `due(now, limit)`
    - _Requirements: 2.4, 4.2, 4.3, 4.4, 15.1_
  - [x] 4.3 Write property test for the gap ledger fold
    - **Property 5: Gap ledger fold**
    - **Validates: Requirements 4.2, 4.3, 4.4**

- [x] 5. API connectors
  - [x] 5.1 Add `tests/fakes/fake_wikimedia.py`
    - MockTransport serving per-article, top, aggregate, Action API (with `continue`), siteinfo, wbgetentities, WDQS and dump files (HEAD, GET, Range); injectable 404/429/503/plain-text errors and truncation; scenario data includes the Facebook,\_Inc./Meta_Platforms rename, a pre-creation title and non-ASCII titles; labelled synthetic
    - _Requirements: Testing strategy_
  - [x] 5.2 Implement `sources/pageviews_api.py`
    - Full-history and range modes, configurable agent, 404 → `no_data`, contract violation → `bronze/rejected/`; integration tests with the fake
    - _Requirements: 3.1, 3.2, 3.3, 3.4, 3.5_
  - [x] 5.3 Implement `sources/top_api.py` and `sources/aggregate_api.py`
    - Gap events on 404, close on later 200, flapping-404 scenario test; aggregate total per date
    - _Requirements: 4.1, 4.2, 4.3, 4.4, 4.5, 14.3_

- [x] 6. Checkpoint — client, contracts, bronze and API connectors
  - Ensure all tests pass on Windows locally and in CI on Linux and Windows; ask the owner if questions arise

- [x] 7. Daily dump connector
  - [x] 7.1 Download and integrity in `sources/dumps.py`
    - `probe_latest()` via HEAD stepping back ≤ 3 days; 404 → `not_available`; multistream bz2 decompression with CRC/EOF detection → `corrupt_file`; temp file deleted on success and failure; optional checksum verification hook
    - _Requirements: 5.1, 5.2, 5.3, 5.4, 5.5, 13.2_
  - [x] 7.2 Write property test for multistream bz2 integrity
    - **Property 6: Multistream bz2 integrity**
    - **Validates: Requirements 5.3**
  - [x] 7.3 Line parser and hourly decoder
    - Both row shapes; hour letters A–X; counts for malformed, invalid UTF-8 and hourly-sum mismatches
    - _Requirements: 6.1, 6.2, 6.3_
  - [x] 7.4 Write property test for dump line round trip
    - **Property 7: Dump line round trip**
    - **Validates: Requirements 6.1, 6.2**
  - [x] 7.5 DuckDB extraction
    - Byte-prefix filter per configured project → temp TSV normalized to 7 columns (including the main-namespace flag) → DuckDB `read_csv` with explicit types and `memory_limit` from `ingest.max_memory_mb`; select tracked ∪ top-N main namespace; write sorted, zstd `extract.parquet` and `_source.json` (design schema)
    - _Requirements: 2.3, 6.4, 6.5, 6.6, 6.7_
  - [x] 7.6 Write property test for extraction vs reference model
    - **Property 8: Extraction equals reference model**
    - **Validates: Requirements 6.3, 6.4, 6.5**
  - [x] 7.7 Write property test for deterministic extraction
    - **Property 9: Deterministic extraction**
    - **Validates: Requirements 6.6**
  - [x] 7.8 Synthetic dump fixture and benchmark script
    - Generator for a ~50 k-line multistream `.bz2` (several projects, both shapes, unicode, malformed lines, non-main namespaces); integration test asserting counts and selection
    - `benchmarks/bench_dump_extract.py --date YYYY-MM-DD` printing download s, decompress s, rows, extract bytes and peak RSS as JSON (manual; downloads one real file)
    - _Requirements: 6.7, Testing strategy_

- [x] 8. Ingest validator
  - [x] 8.1 Implement `ingest/validate.py`
    - Rules of Req. 14.1–14.3, 14.5–14.7 with thresholds from config and `config/known_anomalies.yaml`; results to `ops/dq_results`; failed date keeps previous data and writes `bronze/rejected/`
    - _Requirements: 14.1, 14.2, 14.3, 14.5, 14.6, 14.7_
  - [x] 8.2 Write property test that validation never removes data
    - **Property 14: Validation never removes data**
    - **Validates: Requirements 14.6**
  - [x] 8.3 Seeded-bad data-quality tests
    - One failing and one passing fixture per rule in `tests/integration/test_ingest_dq.py`, including a legitimate single-title spike that must pass with a flag
    - _Requirements: 14.1, 14.2, 14.3, 14.6, 14.7_

- [x] 9. Metadata, Wikidata and seeding
  - [x] 9.1 Implement `sources/mediawiki.py`
    - Resolve ≤ 50 titles per request, redirects with continuation, siteinfo namespaces and aliases cached per run
    - _Requirements: 7.1, 7.2, 7.3_
  - [x] 9.2 Implement `sources/wikidata.py`
    - `wbgetentities` batches ≤ 50 with the listed claims and sitelinks; WDQS with ≥ 5 s spacing and 60 s timeout
    - _Requirements: 8.1, 8.2_
  - [x] 9.3 Implement `ingest/seeding.py` and `config/categories.yaml`
    - WDQS per category mapping, discovery from top lists, YAML additions/removals, inclusion reasons, material-redirect threshold; draft class mappings for all 14 categories marked `status: draft` for owner review
    - _Requirements: 8.2, 8.3, 8.4_
  - [x] 9.4 Write property test for seed merge
    - **Property 11: Seed merge**
    - **Validates: Requirements 8.3**

- [x] 10. Orchestration and CLI
  - [x] 10.1 Implement `ingest/plan.py`
    - `target_dates()`, backfill work lists, chunking
    - _Requirements: 12.1, 13.1_
  - [x] 10.2 Write property test for target dates
    - **Property 13: Target dates**
    - **Validates: Requirements 13.1**
  - [x] 10.3 Implement `ingest/backfill.py` and `wikitrends backfill`
    - Chunked processing, skip stored keys, `--refresh`, checkpoint every `checkpoint_minutes` via carry-forward publish, stop before `max_runtime_minutes`, summary (Req. 12.4); budget exhaustion exits 0
    - _Requirements: 1.5, 12.1, 12.2, 12.4_
  - [x] 10.4 Write property test for interrupted backfill confluence
    - **Property 12: Interrupted backfill confluence**
    - **Validates: Requirements 11.1, 11.3, 12.3**
  - [x] 10.5 Implement `ingest/decision.py`
    - Load and validate `config/source_decision.yaml`; default API-primary when absent; pure `decide(measured) -> decision` implementing Req. 10.1 with boundary tests
    - _Requirements: 10.1, 10.2, 10.3, 10.4_
  - [x] 10.6 Implement `ingest/daily.py` and `wikitrends ingest daily`
    - Target dates, source routing, `--final-attempt` fallback, later replacement of fallback days, 3-day API window, rotating 20-title cross-source check, metadata (≤ 500) and gap retries (≤ 50), extract retention cleanup, run summary JSON; exit without checkpoint when nothing is new
    - _Requirements: 10.5, 13.1, 13.2, 13.3, 13.4, 13.5, 13.6, 15.3, 15.4_
  - [x] 10.7 Implement `wikitrends ops compact`
    - Monthly merge of ops tables and bronze batches with index update; delete merged files only after the merged file is verified
    - _Requirements: 15.2, 17.5_
  - [x] 10.8 Write property test for compaction
    - **Property 15: Compaction preserves rows**
    - **Validates: Requirements 15.2**
  - [x] 10.9 Integration tests for runs
    - Daily catch-up after a 3-day gap; fallback then replacement; crash between batch write and index save; budget exhaustion; replay of the same fixture twice gives identical index and extract hashes
    - _Requirements: 12.3, 13.1, 13.3, 13.4, 1.5_

- [x] 11. Checkpoint — full ingestion on fakes
  - Ensure all tests pass on Windows and Linux, coverage of new modules ≥ 90 % branch; ask the owner if questions arise

- [x] 12. Workflows
  - [x] 12.1 Add `.github/workflows/ingest-daily.yml` and `backfill.yml`
    - Manual dispatch only, comment out cron until D-S1 through D-S3 are resolved. As in Req. 16.1–16.5 and 17.4: concurrency `lake-writer`, `contents: write` only on the publishing job, SHA-pinned actions, `timeout-minutes: 340`, partial restore, carry-forward publish, job summary from the run summary JSON, minutes and counters printed; snapshots use the same repository (`${{ github.repository }}`) unless the owner decides otherwise
    - _Requirements: 16.1, 16.2, 16.3, 16.4, 16.5, 17.4_
  - [x] 12.2 Add a CI dry-run job
    - Runs `ingest daily` and `backfill` against the fake Wikimedia server and local snapshot backend on ubuntu-latest; actionlint passes
    - _Requirements: 16.3, 16.4, 16.5_

- [x] 13. Reconciliation study tooling
  - [x] 13.1 Implement `wikitrends study reconcile` and `.github/workflows/study.yml` (manual dispatch)
    - Seeded sample selection writing `research/reconcile/sample.yaml`; date list from design; per-pair comparison table (Parquet + CSV); metric functions (exact share, median, p99 relative difference, aggregate bias per stratum) with unit tests on hand-computed cases; report renderer that fills `docs/benchmarks/dump-api-reconciliation.md` only from the comparison table
    - _Requirements: 9.1, 9.2, 9.3, 9.4, 9.5, 9.6_
  - [x] 13.2 Opt-in live smoke tests
    - `tests/live/test_endpoints.py` (`-m live`): one request per endpoint with the real User-Agent; skipped unless `WIKITRENDS_LIVE=1`
    - _Requirements: Testing strategy_

- [ ] 14. Documentation
  - [ ] 14.1 Update docs
    - `DATA_DICTIONARY.md` (bronze record, extract, `_source.json`, ops tables, index); `METHODOLOGY.md` sources section (API-primary default and the decision rule); `docs/storage-lifecycle.md` (carry-forward, compaction, 30-day extracts); `docs/runbooks/ingestion.md` (backfill, daily, recovering gaps, running the study); `CHANGELOG.md`
    - _Requirements: 2.3, 9.6, 10.2, 15.2_

- [ ] 15. Final checkpoint
  - Ensure all tests pass on Windows and Linux in CI; ask the owner if questions arise

## Notes

Operational steps after implementation (owner-approved runs, not coding tasks):

1. Resolve owner decisions D-S1 to D-S3 (design, Architecture review).
2. Run `bench_dump_extract.py` on one real day; record in `docs/benchmarks/README.md`.
3. Run the study workflow; review the report; record `config/source_decision.yaml`.
4. Owner reviews `config/categories.yaml`, then `ingest seed`; owner spot-checks 20 topics per category.
5. Run backfills: metadata → per-article → top; publish gap summary.
6. Enable the daily schedule; completion criterion: 5 consecutive green daily runs including one catch-up, zero 429s in normal runs.

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1.1", "2.1", "3.1", "3.4"] },
    { "id": 1, "tasks": ["1.2", "2.2", "2.3", "2.5", "3.2", "3.3", "3.5"] },
    { "id": 2, "tasks": ["2.4", "4.1", "4.2", "5.1"] },
    { "id": 3, "tasks": ["4.3", "5.2", "5.3", "7.1", "7.3", "9.1", "9.2"] },
    { "id": 4, "tasks": ["6", "7.2", "7.4", "7.5", "9.3"] },
    { "id": 5, "tasks": ["7.6", "7.7", "7.8", "8.1", "9.4"] },
    { "id": 6, "tasks": ["8.2", "8.3", "10.1", "10.5"] },
    { "id": 7, "tasks": ["10.2", "10.3", "10.6", "10.7"] },
    { "id": 8, "tasks": ["10.4", "10.8", "10.9"] },
    { "id": 9, "tasks": ["11"] },
    { "id": 10, "tasks": ["12.1", "13.1", "13.2"] },
    { "id": 11, "tasks": ["12.2", "14.1"] },
    { "id": 12, "tasks": ["15"] }
  ]
}
```
