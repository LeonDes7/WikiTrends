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

- [ ] 5. Verification
  - [x] Run local offline verification in an isolated Windows directory. Ruff, formatting, mypy and actionlint passed. Pytest including dbt passed 286 tests with the live test deselected.
  - [ ] 5.1 Run ruff, format, mypy and the offline pytest suite in `ci.yml` on Linux and Windows
    - _Requirements: 5.1, 5.2, 5.3_
    - The CI result is recorded on the pushed commit. Python jobs cover both platforms and the separate dbt job runs on Ubuntu.

## Notes

- Every task is offline. Live backfill, live collection, scheduling and cutover are outside this spec.
- The Phase 3 snapshot restore reconciliation for `lake-20261225T045839Z-f85fba` is outside this spec and still gates cutover.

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
