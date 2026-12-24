# Implementation Plan

## Overview

Implements [requirements.md](requirements.md) per [design.md](design.md). Tests are offline; no
live requests. Keep all existing tests and capabilities (new behavior is selected by config).

## Tasks

- [ ] 1. Apply v1 ingestion defaults
  - [ ] 1.1 Add `history_days`, `use_dumps`, `max_topics`, `discovery` to `IngestSettings` and `pipeline.yaml`
    - Backfill start defaults to the history window; existing dump tests set `use_dumps: true`
    - _Requirements: 1.1_
  - [ ] 1.2 Skip all dump and aggregate calls when `use_dumps` is false, with the 95 % completeness rule
    - Regression test: API returns no value for yesterday → `not_available`, retried next run
    - _Requirements: 1.2, 1.6_
  - [ ] 1.3 Replace `config/categories.yaml` with the 14 categories and cap topic selection
    - Multiple classes per category, `verified: false` where unchecked, discovery off by default
    - _Requirements: 1.3, 1.4, 1.5_
  - [ ] 1.4 Write property test for the topic cap
    - **Property 1: Topic cap and priority**
    - **Validates: Requirements 1.3**

- [ ] 2. Build silver and topics
  - [ ] 2.1 Add the synthetic fixture lake and `warehouse/inputs.py`
    - _Requirements: 2.1, 2.3, 2.4_
  - [ ] 2.2 Add `stg_pageviews` and silver dedup models with dbt tests
    - _Requirements: 2.1, 2.2_
  - [ ] 2.3 Write property test for silver deduplication
    - **Property 2: Silver deduplication**
    - **Validates: Requirements 2.1, 2.2, 2.3, 2.4**
  - [ ] 2.4 Add `warehouse/slugs.py`, `dim_topic` and `fct_topic_daily`
    - _Requirements: 3.1, 3.2, 3.3, 3.4, 3.5, 3.6, 6.3_
  - [ ] 2.5 Write property tests for summation and slugs
    - **Properties 3 and 4**
    - **Validates: Requirements 3.1, 3.2, 3.3, 3.4, 3.5, 6.3**

- [ ] 3. Build analytics
  - [ ] 3.1 Add `agg_topic_period` and `agg_topic_stats`
    - _Requirements: 4.1, 4.2, 4.3, 4.4, 4.5_
  - [ ] 3.2 Add ranking and trending models
    - _Requirements: 5.1, 5.2_
  - [ ] 3.3 Write property tests for metrics and ranking
    - **Properties 5 and 6**
    - **Validates: Requirements 4.1, 4.2, 4.3, 4.4, 4.5, 5.1, 5.2**

- [ ] 4. Checkpoint
  - Ensure all tests pass, ask the user if questions arise.

- [ ] 5. Gate and export
  - [ ] 5.1 Implement `transform` and `validate` with `quality/gate.py`
    - Temp output promoted only on pass
    - _Requirements: 6.1, 7.1, 7.2, 7.3, 7.4_
  - [ ] 5.2 Implement export contracts, schema generation and `export`
    - _Requirements: 5.3, 8.1, 8.2, 8.3, 8.4, 8.5, 8.6_
  - [ ] 5.3 Write property test for deterministic export
    - **Property 7: Deterministic export**
    - **Validates: Requirements 6.2, 8.2, 8.3**
  - [ ] 5.4 Add end-to-end, failed-gate and contract fingerprint tests
    - _Requirements: 7.4, 8.4_

- [ ] 6. Benchmark and document
  - [ ] 6.1 Add `benchmarks/bench_warehouse.py` and record measured results
    - _Requirements: 8.6_
  - [ ] 6.2 Update DATA_DICTIONARY.md, METHODOLOGY.md and CHANGELOG.md
    - Also update old spec numbers in CLI placeholder text and `web/src/lib/freshness.ts`
    - _Requirements: 3.5, 5.3_

- [ ] 7. Final checkpoint
  - Ensure all tests pass on Linux and Windows, ask the user if questions arise.

## Notes

- Orchestrating restore → transform → validate → export → publish → deploy belongs to Spec 06.
- Live seeding and backfill wait for D-S1 to D-S3 and the category review.

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1.1"] },
    { "id": 1, "tasks": ["1.2", "1.3", "2.1"] },
    { "id": 2, "tasks": ["1.4", "2.2"] },
    { "id": 3, "tasks": ["2.3", "2.4"] },
    { "id": 4, "tasks": ["2.5", "3.1"] },
    { "id": 5, "tasks": ["3.2"] },
    { "id": 6, "tasks": ["3.3", "4"] },
    { "id": 7, "tasks": ["5.1"] },
    { "id": 8, "tasks": ["5.2"] },
    { "id": 9, "tasks": ["5.3", "5.4", "6.1"] },
    { "id": 10, "tasks": ["6.2", "7"] }
  ]
}
```
