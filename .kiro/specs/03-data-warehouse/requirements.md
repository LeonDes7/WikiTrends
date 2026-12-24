# Spec 03 — Data Warehouse and Transformation: Requirements

## Introduction

Turn bronze into typed silver tables and analytical gold tables with dbt-duckdb, with topic
identity, categories, missing-data semantics, data-quality tests and reproducible rebuilds.
Metric formulas (growth, breakouts) belong to Spec 04; this spec provides the clean daily series.

Dependencies: Specs 01, 02. Blocks: Specs 04, 05.

## Requirement 1 — Silver pageviews

**User story:** As an analyst, I want one deduplicated, typed table of daily views at source grain,
so that every downstream number has a single origin.

1. THE model `stg_pageviews_daily` SHALL have grain (project, title_key, date, agent) and a
   uniqueness test on it.
2. THE model SHALL combine sources `api`, `dump_daily` and `api_fallback` using a configured
   precedence (default: dump_daily > api > api_fallback) and SHALL record the chosen source.
3. WHEN two sources disagree for the same key THE system SHALL keep the preferred value and write the
   disagreement (both values, relative difference) to a reconciliation table.
4. THE model SHALL contain only observed rows; it SHALL NOT insert zeros.
5. `title_key` SHALL be normalized (NFC, spaces → underscores, first letter upper-cased for enwiki).

## Requirement 2 — Silver top lists

1. THE model `stg_wiki_top_daily` SHALL have grain (project, date, access, title_key) and keep
   `source_rank` as published plus `source` (`top_api` or `dump_daily`).
2. THE model SHALL flag non-article pages (namespace prefixes, `Main_Page`, `-`) without deleting them.

## Requirement 3 — Pages, entities and sitelinks

1. `stg_pages` SHALL keep a dated snapshot history of (project, title_key) → page_id, is_redirect,
   redirect_target, qid.
2. `stg_entities` SHALL hold per QID: English label, English description, P31 classes, key dates
   (P577, P570, P571), sitelink count.
3. `stg_sitelinks` SHALL map (qid, project) → title_key.

## Requirement 4 — Topic identity

**User story:** As a visitor, I want a topic's history to stay continuous through renames, so that
charts do not drop to zero when an article moves.

1. `dim_topic` SHALL have one row per tracked topic keyed by `topic_id` (= QID, or `T` + page_id when
   no QID exists) with a stable `slug`.
2. A slug, once assigned, SHALL NOT change; `slug_history` SHALL map retired slugs to topic_ids.
3. Slugs SHALL be lowercase ASCII with hyphens, derived from the English label; collisions SHALL be
   resolved deterministically by appending a disambiguator derived from the QID.
4. `topic_title_set` SHALL list, per topic and project, the primary title, former titles and
   redirects whose lifetime views exceed a configured share (default 1 %) of the topic's total.
5. `fct_topic_daily` SHALL sum views over the title set per (topic, project, date).
6. IF two tracked topics claim the same title THEN the build SHALL fail a test naming both topics.

## Requirement 5 — Observation status

**User story:** As a visitor, I want gaps to look like gaps, so that I am not misled by fake zeros.

1. `fct_topic_daily` SHALL contain one row per (topic, project, date) from the topic's first
   observed date to the universe's latest complete date.
2. Each row SHALL carry `observation_status`: `observed`; `zero_implied` (page existed, no row, and
   the source is known to omit zero days — only if Spec 02 task 1 confirms that behavior);
   `missing` (source gap or not yet available); `before_creation` is represented by absence of rows.
3. `views` SHALL be NULL for `missing` and 0 only for `zero_implied`.

## Requirement 6 — Categories

1. `dim_category` SHALL load the 14 top-level categories and subcategories from
   `config/categories.yaml` (as a dbt seed or generated seed).
2. `bridge_topic_category` SHALL assign categories from Wikidata classes via a class→category map,
   then apply `config/topics/*.yaml` overrides, recording `source` (`wikidata`/`manual`).
3. Each topic SHALL have exactly one primary category, or `uncategorized`.

## Requirement 7 — Partitioning, idempotency and reprocessing

1. Silver tables SHALL be written as Parquet partitioned by `project` and `month`.
2. WHEN `wikitrends transform` runs for a set of months THE system SHALL overwrite exactly those
   partitions and update the partition manifest.
3. Running transform twice over the same bronze SHALL produce identical partition content hashes.
4. `wikitrends rebuild --dataset X --from YYYY-MM --to YYYY-MM` SHALL re-derive only those partitions.

## Requirement 8 — Data-quality gate

1. THE build SHALL test: grain uniqueness for every model; non-null keys; `views >= 0`; dates within
   [2015-07-01, latest source date]; accepted values for enums.
2. THE gate SHALL check freshness (latest complete date ≥ today − 2 days), and row-count change
   versus the previous run within configured bounds.
3. THE gate SHALL check API-vs-dump reconciliation on the sample: median relative difference ≤ 1 %.
4. IF any `error`-severity check fails THEN `wikitrends validate` SHALL exit with the DQ exit code and
   publishing SHALL NOT run.
5. All results SHALL be written to `ops/dq_results`.

## Requirement 9 — Data-quality coverage (owner requirement C)

THE data-quality gate SHALL include, each with a documented severity and threshold:

1. Duplicate records: uniqueness of every model grain.
2. Missing observations: per-topic gap detection against the gap ledger; share of tracked topics
   missing the latest date.
3. Invalid pageview counts: negative, non-integer or implausibly large values (above the
   project's total daily views from the aggregate endpoint).
4. Unexpected schema changes: bronze payloads validated by Pydantic; a schema-fingerprint check
   on every Parquet dataset fails the build when columns or types change without a migration.
5. Broken entity relationships: every fact row joins to `dim_topic`; every topic has a title set
   and a category; no title claimed by two topics.
6. Renames and redirects: topics whose primary title changed since the last run are listed in
   the run report; continuity test across the rename date.
7. Suspicious traffic: automated-traffic flags from Spec 04 are counted per run; no data is
   removed automatically (Spec 04 Req. 5).
8. Abnormal volume changes: row counts per dataset and partition compared with the previous run
   and the trailing 7-run median; deviations beyond configured bounds fail or warn.

## Testing requirements

- dbt unit tests for title normalization, source precedence, title-set summation (Facebook/Meta
  shaped fixture), observation status assignment, slug generation and collision handling.
- Replay test (pytest) asserting identical hashes across two runs.
- Fixture lake under `pipeline/tests/fixtures/lake/` used by CI.

## Completion criteria

- Silver and gold build from the real lake in CI in under 5 minutes.
- Replay test passes. DQ gate passes on real data and fails on a seeded-bad fixture.
- `DATA_DICTIONARY.md` documents every silver and gold column.
- A renamed topic (Meta Platforms) shows a continuous series across 2021-10-28.
