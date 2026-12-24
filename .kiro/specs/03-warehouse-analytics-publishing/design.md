# Design Document

## Overview

A full rebuild from bronze to JSON. At v1 scale silver holds about 1.1 million rows (1,000 topics
× 1,096 days) [Estimate], so incremental models and partitioning are unnecessary. Ingestion stays
incremental.

Simplifications against the archived Specs 03/04: one data source (per-article API), no dumps,
no observation-status enum (null means missing), no category bridge, no subcategories, no
breakout model, redirects not summed (former titles are listed by hand in `config/topics/`, and
METHODOLOGY.md discloses this).

## Architecture

```mermaid
flowchart LR
  B[(bronze: per-article batches, seeds)] --> S[silver.pageviews_daily]
  C[config: categories, topics] --> T[dim_topic + slugs]
  B --> T
  S --> F[fct_topic_daily]
  T --> F
  F --> A[agg weekly/monthly, stats, rankings]
  A --> Q{validate}
  Q -- pass --> E[export JSON] --> P[snapshot publish]
  Q -- fail --> K[keep previous export, exit 4]
```

## Components and Interfaces

| Component | Responsibility |
|---|---|
| `ingest/` (existing) | Add `history_days`, `use_dumps`, `max_topics`, `discovery`, completeness rule |
| `warehouse/inputs.py` | Read gzip NDJSON `SourceRecord`s and latest seed candidates; validate with existing contracts; write typed Parquet staging inputs |
| `warehouse/slugs.py` | Pure `assign_slugs(existing, topics)`; persists `state/slugs.parquet` |
| `warehouse/` (dbt) | `stg_pageviews`, `stg_topics` → `int_topic_spine` → marts |
| `quality/gate.py` | Cross-run checks; dbt tests cover model-level checks |
| `export/contracts.py`, `export/writer.py` | Pydantic models, schema generation, atomic directory swap |

Commands: `wikitrends transform`, `validate [--allow-shrink]`, `export [--out DIR]` replace the
placeholders. `rebuild` remains a placeholder. Default export directory: `.export/` (git-ignored).

If `config/source_decision.yaml` selects dumps, `transform` fails with a configuration error:
dump-derived silver is V2 work.

**Completeness rule (finding in current code).** `ingest/daily.py` `compare()` returns "available"
when the API answers without the target date, so the date is recorded as ingested. Today the dump
probe usually hides this. With `use_dumps: false`, the latest target is yesterday and the 95 %
rule in Requirement 1.6 decides the status.

**Categories.** `config/categories.yaml` holds 14 entries, each with a display name, a cap and a
list of Wikidata classes (may be empty, filled by manual topics). Caps sum to at most 1,000. The
current draft uses a different category set and caps summing to 1,950. Class QIDs not verified
against Wikidata are marked `verified: false`; live seeding requires owner review.

## Data Models

| Table | Grain | Columns |
|---|---|---|
| `silver/pageviews_daily` | title, date | title, date, views, requested_at, run_id |
| `gold/dim_topic` | topic | qid, slug, title, label, category, former_titles, first_date, wiki_url |
| `gold/fct_topic_daily` | topic, date | qid, date, views (nullable) |
| `gold/agg_topic_period` | topic, grain, period | qid, grain (`week`/`month`), start, views, complete |
| `gold/agg_topic_stats` | topic | latest_views, pct_1d, pct_7d, pct_30d, pct_yoy, delta_7d, peak_views, peak_date, avg_daily, rank_all, rank_category |

`label` is the article title with underscores replaced by spaces. Each table is one Parquet file,
sorted by its grain.

Export (`schema_version: 1`):

| File | Content |
|---|---|
| `meta/freshness.json` | Requirement 8.5 |
| `index.json` | universe, size, as_of, one row per topic: slug, label, category, stats, 30-point sparkline |
| `home.json` | top 20 slugs for most viewed, trending, gainers, losers; top 5 per category |
| `topics/{slug}.json` | metadata, stats, daily `{start, views[]}`, weekly and monthly `{start, views, complete}` |

Category pages filter `index.json`, so no per-category files are needed. Search uses `index.json`.

## Correctness Properties

### Property 1: Topic cap and priority
For any candidate sets and caps, selection has at most `max_topics` unique QIDs, includes manual
additions first and is independent of input order.
**Validates: Requirements 1.3**

### Property 2: Silver deduplication
For any set of overlapping records in any order, silver has one row per (title, date), its value
comes from the latest request, and no date appears that no record contained.
**Validates: Requirements 2.1, 2.2, 2.3, 2.4**

### Property 3: Title-set summation and missing values
For any topic series with gaps, views equal the sum over the Title_Set when the primary title is
observed, are null otherwise, and no row precedes the first observed date.
**Validates: Requirements 3.2, 3.3, 3.4, 3.5**

### Property 4: Slug stability
For any sequence of topic sets, slugs are unique, lowercase and unchanged once assigned.
**Validates: Requirements 3.1, 6.3**

### Property 5: Metrics match a reference
For any series with gaps, SQL period sums, changes, peak and average equal a pure Python
reference implementation.
**Validates: Requirements 4.1, 4.2, 4.3, 4.4, 4.5**

### Property 6: Ranking order
For any views with ties and nulls, ranks follow views then QID, nulls are unranked, and trending
lists are sorted and contain no nulls.
**Validates: Requirements 5.1, 5.2**

### Property 7: Deterministic export
For any fixture input, two runs give identical exports apart from run id, sha and timestamps, and
every file validates and round-trips through its contract.
**Validates: Requirements 6.2, 8.2, 8.3**

## Error Handling

| Condition | Result |
|---|---|
| Unreadable or invalid bronze record | Exit 5 (storage), nothing written |
| No seed candidates | Exit 2 with instruction to seed |
| Duplicate title claim, failed dbt test, gate failure | Exit 4, previous export and snapshot unchanged |
| Export validation failure | Temp directory removed, previous export kept, exit 4 |

Transform writes to a temporary directory and moves tables into the lake only after the gate
passes.

## Testing Strategy

All tests are offline on a small synthetic fixture lake (rename, gaps, tie, late title, low base,
year of history for year-over-year). Unit and example tests for config and gate rules; Hypothesis
(≥ 100 examples; SQL-backed properties may batch many series per DuckDB run) for Properties 1-7;
dbt tests for grains and keys; one end-to-end test `transform → validate → export`; a failing-gate
test proving the old export survives. A benchmark script generates synthetic 1,000 × 1,096 input
and records duration, peak memory and export size in `docs/benchmarks/`. Linux and Windows CI.
