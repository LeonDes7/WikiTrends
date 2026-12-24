# Spec 03 — Data Warehouse and Transformation: Design

## Execution model

```
wikitrends transform
  1. download required lake objects to a local work dir (bronze for affected months, all silver)
  2. dbt build --select staging+  (dbt-duckdb, in-memory or file DuckDB under the work dir)
  3. write affected silver partitions via COPY ... TO ... (FORMAT parquet, COMPRESSION zstd)
  4. write gold tables (full rebuild) and partition_manifest
  5. upload changed objects; manifest last (commit marker)
```

dbt-duckdb reads bronze with `read_json_auto`/`read_parquet` external sources. "Affected months" are
derived from bronze objects newer than the manifest entry for that partition.

Why full-rebuild gold: at ≤ 27 M rows, DuckDB rebuilds window metrics in seconds to a few minutes
[Estimate, benchmark in task 7]. Incremental gold adds lookback bugs for no benefit at this size.
ARCHITECTURE.md §9 defines the trigger to change this.

## dbt layout

```
warehouse/
  models/
    staging/      stg_pageviews_daily, stg_wiki_top_daily, stg_pages, stg_entities, stg_sitelinks
    intermediate/ int_title_resolution, int_topic_title_set, int_topic_daily_spine
    marts/        dim_topic, dim_category, bridge_topic_category, topic_title_set,
                  fct_topic_daily, fct_wiki_leaderboard, agg_category_daily, slug_history
  seeds/          category_class_map.csv
  macros/         normalize_title.sql, source_precedence.sql
  tests/          singular tests (title conflicts, continuity)
```

## Key logic

**Source precedence** — `row_number() over (partition by project, title_key, date, agent order by
precedence, ingested_at desc) = 1`.

**Title set** — union of: Action API resolution of the topic's sitelink title (primary), redirects
listed for it, and titles found in bronze history that now redirect to it (former titles). Keep
redirects where `sum(views)` over history ≥ `title_share_min` × topic total.

**Spine** — `generate_series(first_observed_date, universe_latest_date, interval 1 day)` per topic;
left join summed views; status assignment per Requirement 5.

**Universe latest complete date** — the max date for which ≥ 99 % of tracked topics have an
observed row (configurable), so that a few lagging titles (seen in Phase 0) do not hold back the
site, while those titles show `missing` for that day.

**Slug** — `unidecode(label)` → lowercase → non-alphanumerics to `-` → trim. Collision:
append `-` + lowercase QID (e.g. `mercury-q308`). Persisted in `slug_history` so it is stable even
when labels change.

## Data dictionary

`DATA_DICTIONARY.md` is generated from dbt `schema.yml` descriptions (script in task 8) so docs and
models cannot drift.

## Testing

- dbt unit tests with small inline fixtures for each key logic block above.
- Singular test: no title claimed by two topics.
- Singular test: for each topic, no gap of ≥ 3 consecutive `missing` days unless listed in the gap
  ledger (warn severity).
- Replay: pytest runs `transform` twice on the fixture lake and compares SHA-256 of every
  output partition (excluding `ingested_at` columns by projecting them out before hashing).
