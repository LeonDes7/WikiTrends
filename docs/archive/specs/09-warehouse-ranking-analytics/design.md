# Design Document

## Overview

Spec 09 adds the analytical layer that Spec 07 planned and Spec 08 did not build. It reads only what Spec 08 publishes or stores, and it adds Parquet outputs, a SQL reference, snapshot checks and replay tests. It writes into the existing `weekly/` package and `pipeline/tests/`. It does not touch V1.

Labels follow Spec 07: **[Built]** present at `d69aecc`, **[Gap]** not present.

## Current state audit (commit d69aecc, branch v2)

| Capability | Where | Status |
|---|---|---|
| Week planning and completeness status | `weekly/plan.py` | [Built], tested in `test_weekly_plan.py` |
| Cleaning, exclusions, deduplication | `weekly/clean.py` | [Built], `test_dedup`, `test_exclusions` |
| Title resolution with budget and cache | `weekly/resolve.py` | [Built], `test_caps` |
| Ranking with tie-breakers | `weekly/rank.py` `rank()` | [Built], checked only against a Python reference (`test_reference`) |
| Movement badges and streaks | `weekly/rank.py` `movement()` | [Built], `test_streak`. The badges are the movement labels: rising, falling, steady, new, returning, unknown |
| Publish gate | `weekly/publish.py` `gate()`, Pydantic models | [Built], `test_gate` |
| JSON schemas and SHA-256 pins | `schemas/v2/`, `test_v2_schema_fingerprints` | [Built] |
| Retention | `publish.py` `expired()`, backfill retention | [Built], `test_retention` |
| Checkpointed publication | `publish.py` `checkpoint()`, `SnapshotStore` | [Built] |
| Silver and gold as Parquet | none. Silver is `.json.gz`, gold is `.json` | [Gap] against `ARCHITECTURE.md` section 4 |
| Top_daily as Parquet | none (Spec 07 storage table) | [Gap] |
| DuckDB or dbt ranking | none. No DuckDB or dbt code in V2 | [Gap] against the Spec 07 ranker design |
| Grain checks on restored snapshots | only the publish-time gate | [Gap] |
| Replay hash comparison | none. Tests check counts and revisions, not hashes | [Gap] against `ARCHITECTURE.md` section 8 |

Items marked [Built] are not rebuilt in this spec.

## Approved owner decisions

| ID | Decision | Approved choice | Reason |
|---|---|---|---|
| D9-1 | Parquet alongside the JSON files, or replace the JSON silver and gold files | Alongside. Remove JSON only after a later owner approval | JSON stays the tested public contract, and Parquet is added with no loss |
| D9-2 | SQL reference in `pipeline/` with DuckDB, or a new dbt project | DuckDB in `pipeline/`, no new dbt project | Spec 07 named dbt. A second dbt project adds CI and maintenance cost, and the V1 `warehouse/` project must stay untouched. Accepting this is a deviation from Spec 07 |
| D9-3 | Record the V2 Parquet layout in `ARCHITECTURE.md` before code | Yes, with a short rationale | `docs/guidelines/conventions.md` requires the architecture file to change before the code does. The V2 layout (week partitions, not project and month) differs from section 4 |

The owner approved D9-1, D9-2 and D9-3 before implementation. D9-1 preserves JSON
and JSON.gz alongside Parquet. D9-2 departs from Spec 07's dbt plan by using the
existing DuckDB dependency in `pipeline/` for an independent SQL reference. D9-3
is recorded in [Architecture section 4](../../../../ARCHITECTURE.md#4-layers).

## Architecture

```mermaid
flowchart LR
  B[(bronze JSON.gz, Spec 08)] --> S[Clean observations, Spec 08]
  S --> P1[(silver Parquet, new)]
  S --> R[rank.py, Spec 08]
  P1 --> Q[SQL_Reference, new]
  R --> G[(gold JSON, Spec 08)]
  Q -. compared in tests .- R
  G --> P2[(gold Parquet, new)]
  P2 --> V[Stored_Snapshot_Check, new]
  V --> X{exit 0 or 4}
```

## Components and Interfaces

| Module (`weekly/`, new unless noted) | Responsibility | Reuses |
|---|---|---|
| `parquet.py` | Column types for silver and gold, DuckDB `COPY` writers with zstd and fixed order | DuckDB, models from `models.py` |
| `reference.py` | SQL_Reference queries for ranking, movement and streaks | DuckDB; no import of `rank.py` |
| `verify.py` | Stored_Snapshot_Check for silver and gold | DuckDB, `DataQualityError` |
| `publish.py` (existing, extended) | Writes Parquet next to the JSON files in the same snapshot | `SnapshotStore`, `pack()` |

## Data Models

### Parquet schemas

Silver (`silver/v2_observations/<monday>.parquet`):

| Column | Type | Null | Notes |
|---|---|---|---|
| `date` | DATE | no | Within the Week |
| `title_key` | VARCHAR | no | Spec 02 title rule |
| `rank_published` | INTEGER | no | As delivered |
| `views` | BIGINT | no | At least 0 |
| `excluded` | BOOLEAN | no | |
| `exclusion_reason` | VARCHAR | yes | Only when excluded |
| `duplicate_resolved` | BOOLEAN | no | |
| `source_run_id` | VARCHAR | no | |

Gold (`gold/v2_weeks/<monday>.parquet`), one row per leaderboard record:

| Column | Type | Null | Notes |
|---|---|---|---|
| `week_start` | DATE | no | Monday, UTC |
| `rank` | INTEGER | no | 1 to 1,000 |
| `article_id` | VARCHAR | no | Source title |
| `page_id` | BIGINT | yes | Set when resolved |
| `canonical_title` | VARCHAR | no | |
| `resolution_status` | VARCHAR | no | `resolved` or `unresolved` |
| `observed_views` | BIGINT | no | |
| `observed_days` | INTEGER | no | 1 to 7 |
| `best_daily_rank` | INTEGER | no | |
| `avg_daily_rank` | DOUBLE | no | Rounded to 2 places |
| `previous_rank` | INTEGER | yes | |
| `rank_delta` | INTEGER | yes | |
| `movement` | VARCHAR | no | Accepted set in `models.py` |
| `streak_weeks` | INTEGER | no | At least 1 |
| `streak_censored` | BOOLEAN | no | |
| `flags` | VARCHAR[] | no | May be empty |

## SQL reference

The reference reads silver Parquet for the current week and gold Parquet for earlier weeks.
The caller supplies current title resolution metadata and the set of published dates, including
weeks with empty boards. These inputs distinguish an absent article from a gap in publication.
The query calculates ranks, movement, streaks and flags independently of the Python ranker.

DuckDB `round_even` matches Python's half-even rule. A mean of one to seven integer
ranks cannot land exactly halfway between two hundredths. Property 14 therefore
checks the same SQL expression with eight generated ranks for exact halves and
limits leaderboard comparisons to valid weekly inputs.

Ties follow Spec 07 Requirement 4.2 in both implementations. The comparison is done on sorted records, so row order does not affect the result.

## Stored-snapshot checks

| Check | Table | Rule |
|---|---|---|
| S1 | silver | One row per (date, title_key) |
| S2 | silver | views >= 0; date within the Week |
| S3 | silver | exclusion_reason present only where excluded is true |
| G1 | gold | One row per (week_start, article_id) |
| G2 | gold | ranks are 1..n with no gap or duplicate |
| G3 | gold | observed_days in 1..7; movement in the accepted set |
| G4 | gold | Row count equals the leaderboard_count in the JSON week record |

Any failure raises `DataQualityError` with exit code 4. The check reads a restored copy and never writes to the lake.

The restore path also checks the index, column types, physical order and JSON equality.
For silver the comparison uses the cleaned JSON.gz rows. For gold it uses the exported
board rows and the separate week metadata. The JSON envelope carries the schema version.
Existing JSON-only Spec 08 fixtures lack the required partitions and fail this check.
Rebuild such fixtures from the original bronze inputs in a separate V2 root before use.
There is no automatic migration of existing snapshots.

## Replay procedure

1. Build a Week from fixture bronze into root A.
2. Build the same Week from the same bronze into root B.
3. Compare Parquet bytes. Compare JSON after removing `published_at` and the build's run identifiers.
4. Repeat for an interrupted backfill that is resumed, comparing against an uninterrupted build.
   Both sessions start with copies of the same bronze files. Keep `source_run_id` intact.
   Compare SHA-256 over raw Parquet bytes and sorted, decompressed JSON, including
   the index and exported board. Preserve all ranking, movement and resolution fields.

If DuckDB writes metadata that changes between runs, Property 16 fails. The fix is to pin the writer options in `parquet.py`, not to weaken the comparison.

## Error Handling

| Condition | Behaviour | Result recorded |
|---|---|---|
| Parquet write fails | Publish stops before the snapshot is promoted; the previous valid V2 snapshot stays live | Run record |
| JSON and Parquet disagree for a Week | Stored-snapshot check fails with exit code 4; nothing is trusted from that snapshot | Check log |
| SQL reference and `rank.py` differ | Property test fails; the difference is investigated before any change to ranking | Test output |
| Stored-snapshot check fails | Exit code 4 as a DataQualityError; lake unchanged | Check log |
| Replay bytes differ | Property 16 fails; writer options are pinned before any test is relaxed | Test output |

## Correctness properties

### Property 13: Parquet and JSON equivalence
For any generated Week, the Parquet rows read by DuckDB equal the JSON rows of the same Week.
**Validates: Requirements 1.5**

### Property 14: SQL reference equivalence
For any generated input, including exact-half averages and tied ranks, SQL_Reference output equals `rank.py` and `movement()` output.
**Validates: Requirements 2.2, 2.4**

### Property 15: Grain checks reject seeded faults
For each check in the table above, a snapshot with one seeded fault fails that check, exits with code 4, and leaves the lake byte-identical.
**Validates: Requirements 3.4**

### Property 16: Replay determinism
For any generated bronze input, two builds produce identical Parquet bytes and identical JSON after removing wall-clock fields, and an interrupted and resumed backfill matches an uninterrupted one.
**Validates: Requirements 4.1, 4.2, 4.3**

## Testing strategy

- Offline only: fixture bronze and the Spec 08 fake sources.
- Hypothesis, at least 100 examples for each of Properties 13 to 16.
- The SQL reference is compared with the Python implementation, never used to replace it.
- Each grain check has its own seeded-fault test.
- Checks run in the existing `ci.yml` on Linux and Windows.

## Risks

| Risk | Mitigation |
|---|---|
| Parquet bytes differ between runs because of writer metadata | Pin writer options; fall back to a failing test, not a weaker one |
| Rounding differs between Python and DuckDB | Shared rounding rule and exact-half cases in Property 14 |
| Parquet and JSON drift apart | Property 13 and both written in one publish step |
| Extra storage in the snapshot | Measure the Parquet size per Week in the benchmark; no estimate is recorded as a result |
