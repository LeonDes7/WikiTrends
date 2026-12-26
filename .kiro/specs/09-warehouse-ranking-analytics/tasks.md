# Implementation Plan

## Overview

Spec 09 adds Parquet layers, an independent SQL reference, grain checks on restored snapshots and replay tests to V2. The implementation is offline and limited to `pipeline/src/wikitrends/weekly/` and `pipeline/tests/`. Spec 08 is complete. D9-1 through D9-3 are approved and the V2 layout was recorded in `ARCHITECTURE.md` before code changes.

## Tasks

- [x] 1. Parquet layers
  - [x] 1.1 Define the silver and gold column types in `weekly/parquet.py`, using the field names of the Pydantic models
    - _Requirements: 1.1, 1.2_
  - [x] 1.2 Write silver and gold Parquet with DuckDB `COPY`, zstd and a fixed row order, in the same publish step as the JSON files
    - _Requirements: 1.1, 1.2, 1.3, 1.4_
  - [x] 1.3 Write the Parquet and JSON equivalence property test
    - **Property 13: Parquet and JSON equivalence**
    - **Validates: Requirements 1.5**

- [x] 2. Independent ranking reference
  - [x] 2.1 Write the SQL reference for observed views, observed days, best and average daily rank, and tie-breakers in `weekly/reference.py`
    - _Requirements: 2.1, 2.3_
  - [x] 2.2 Extend the SQL reference to rank delta, movement and streak fields, reading earlier Weeks' gold Parquet
    - _Requirements: 2.1_
  - [x] 2.3 Write the SQL reference equivalence property test, including exact-half averages and tied ranks
    - **Property 14: SQL reference equivalence**
    - **Validates: Requirements 2.2, 2.4**

- [x] 3. Stored-snapshot checks
  - [x] 3.1 Implement checks S1 to S3 and G1 to G4 in `weekly/verify.py`, running on a restored `v2lake-` snapshot
    - _Requirements: 3.1, 3.2, 3.3_
  - [x] 3.2 Write a seeded-fault test for each check, confirming exit code 4 and an unchanged lake
    - **Property 15: Grain checks reject seeded faults**
    - **Validates: Requirements 3.4**

- [x] 4. Replay determinism
  - [x] 4.1 Write the replay test: two builds from the same fixture bronze give identical Parquet bytes and identical JSON after removing wall-clock fields
    - **Property 16: Replay determinism**
    - **Validates: Requirements 4.1, 4.2**
  - [x] 4.2 Write the interrupted-and-resumed backfill test against an uninterrupted build
    - _Requirements: 4.3_

- [x] 5. Verification
  - Local offline verification in an isolated Windows directory: Ruff, formatting, mypy and actionlint passed. Pytest including dbt passed 286 tests with the live test deselected.
  - [x] 5.1 Run ruff, format, mypy and the offline pytest suite in `ci.yml` on Linux and Windows
    - _Requirements: 5.1, 5.2, 5.3_
    - CI run 51874643894 on commit 9635432: success. Both python jobs ran ruff, format, mypy and pytest. The dbt job passed.

## Notes

- Every task is offline. Live backfill, live collection, scheduling and cutover are outside this spec.
- The Phase 3 snapshot restore reconciliation for `lake-20261225T045839Z-f85fba` is outside this spec and still gates cutover.

## Closure (commit 9635432, 2026-12-25)

- Commit `9635432edd42f90aee46e71ed9aa94d4554e74c0` (branch `v2`, descends from `d69aecc`) adds the Parquet writers, the SQL reference, the restored-snapshot checks, the replay tests and the ARCHITECTURE section. It changes no V1 module, V1 workflow or V1 dbt file.
- GitHub Actions run `51874643894` (`CI`, head `9635432`): completed, conclusion success. All seven jobs passed: `workflows`, `secrets`, `ingestion-dry-run`, `python (ubuntu-latest)`, `python (windows-latest)`, `web`, `dbt`. Both python jobs ran `ruff check`, `ruff format --check`, `mypy` and `pytest -m "not live and not dbt"`.
- Owner decisions D9-1, D9-2 and D9-3 are recorded as approved in `design.md`. The ARCHITECTURE section (V2 weekly analytics, Spec 09) matches them.
- Deliverables against the spec:
  - Task 1 (Parquet): `weekly/parquet.py` column types. `write_layers` in `publish.py` writes silver and gold Parquet with zstd and a fixed row order, next to the JSON. Only JSON goes under `export/`. `test_parquet_json` (Property 13) and `test_compressed_partitions_and_failed_write` cover it.
  - Task 2 (SQL reference): `weekly/reference.py` computes totals, ranks, rank delta, movement and streaks in DuckDB. It imports only the `Leader` model, not `rank.py`. `test_sql_equivalence` and `test_exact_halves` (Property 14) run 100 examples each. `test_cutoff_tie` covers the 1,000-title cut.
  - Task 3 (checks): `weekly/verify.py` runs S1 to S3 and G1 to G4 on every restored snapshot, before `Session` uses its history. Silver and gold JSON equivalence are also checked. Failures raise `DataQualityError` (exit code 4), and the verification is read-only. `test_corrupt_restore` (nine rules) and `test_bad_day_counts` (Property 15) cover them.
  - Task 4 (replay): `test_replay_hashes` compares Parquet bytes and JSON with wall-clock fields removed (Property 16). `test_resumed_backfill_matches` compares an interrupted and resumed backfill with an uninterrupted one.
  - Task 5 (verification): closed by the CI run above.
- Not part of Spec 09, and still open on the V2 cutover gate: V2-1 (browser-direct lookup approval and privacy disclosure) and the Phase 3 snapshot restore reconciliation for `lake-20261225T045839Z-f85fba`. Passing CI does not authorize cutover.
- Spec 09 is complete.

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1.1", "2.1"] },
    { "id": 1, "tasks": ["1.2", "2.2"] },
    { "id": 2, "tasks": ["1.3", "2.3", "3.1", "4.1"] },
    { "id": 3, "tasks": ["3.2", "4.2"] },
    { "id": 4, "tasks": ["5.1"] }
  ]
}
```
