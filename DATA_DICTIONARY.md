# Data Dictionary

See the [production V2 contracts](#v2-weekly-discovery-and-ingestion-spec-08).
The opening sections document V1 for rollback and historical interpretation.

The analytics models and grain tests live in `warehouse/models/analytics/`.
All analytics dates are UTC. Each table below is a single Parquet file sorted by its grain.

## Lake layout

| Prefix | Layer | Written by |
|---|---|---|
| `bronze/` | Raw responses and dump extracts | Spec 02 |
| `silver/` | Observed pageviews by title and date | Spec 03 |
| `gold/` | Analytics | Spec 03 |
| `state/` | Stable topic slugs | Spec 03 |
| `ops/runs/` | Run metrics, one Parquet file per run | Spec 01 (`wikitrends.ops.metrics`) |

## `ops/runs/run=<run_id>.parquet` → dbt `stg_ops__runs`

Grain: one row per pipeline command run.

| Column | Type | Description |
|---|---|---|
| `run_id` | VARCHAR | `YYYYMMDDTHHMMSSZ-<6 hex>`; also the correlation id in logs. Unique |
| `command` | VARCHAR | e.g. `snapshot.publish` |
| `status` | VARCHAR | `success`, `failed`, or `budget_exhausted` (resumable stop, exit 0) |
| `exit_code` | INTEGER | 0 ok, 2 config, 3 upstream, 4 data quality, 5 storage, 1 unexpected |
| `error_class` | VARCHAR | Exception class name when failed |
| `git_sha` | VARCHAR | Commit that ran, or `unknown` |
| `pipeline_version` | VARCHAR | Package version |
| `started_at`, `finished_at` | TIMESTAMPTZ | UTC |
| `duration_s` | DOUBLE | Wall-clock seconds, ≥ 0 |
| `peak_rss_bytes` | BIGINT | Peak resident memory of the process (`peak_rss_mib` in dbt) |
| `platform`, `python_version` | VARCHAR | Runtime |
| `counters` | MAP(VARCHAR, BIGINT) | Named counters, see below |

Counters currently emitted:

| Counter | Command | Meaning |
|---|---|---|
| `tracked_topics`, `silver_rows` | `transform` | Seeded QIDs and distinct observed title-days |
| `snapshot_files_total`, `snapshot_bytes_total` | `snapshot.publish` | Files and bytes described by the snapshot |
| `snapshot_blobs_uploaded`, `bytes_uploaded` | `snapshot.publish` | New content actually uploaded |
| `snapshot_blobs_reused` | `snapshot.publish` | Blobs deduplicated against the parent |
| `files_restored`, `bytes_downloaded` | `snapshot.restore` | Restore volume |
| `releases_deleted`, `assets_deleted` | `snapshot.prune` | Retention effect |

## `fct_ops__run_counters`

Grain: (`run_id`, `counter`). Columns: `run_id`, `command`, `started_at`, `counter`, `value`.

## Snapshot manifest (`manifest.json` in each `lake-<id>` release)

| Field | Description |
|---|---|
| `schema_version` | 1 |
| `snapshot_id`, `run_id`, `git_sha`, `created_at` | Identity and provenance |
| `parent_id` | Previous latest valid snapshot, or null |
| `files[]` | `path` (lake key), `sha256`, `bytes`, `stored_in` (snapshot holding the blob) |

## Ingestion records (schema version 1)

Each gzip NDJSON line is one response. The fields are `schema_version`, `source`,
`logical_key`, optional project value `project`, credential-free `url`, HTTP `status`,
`outcome`, UTC `requested_at`, `attempts`, `latency_ms`, `run_id` and `body`.
Outcomes are stored, no_data, contract_violation and failed. A no_data body is null.
A terminal per-article absence can be reused. A missing top list remains eligible for retry.

| Parquet dataset | Grain and fields |
|---|---|
| bronze/_index | Lookup by logical_key with outcome, object_key, one-based line, run_id and stored_at |
| bronze/seeds/run=…/candidates | One project and qid per run with schema_version, title, category, reason, redirects, former_titles and material_redirects |
| bronze/dump_daily/project=…/date=…/extract | Selected title and access rows with schema_version, main_namespace, project, date, title_raw, title_key, page_id, access_method, daily_total, hourly (24 UTC counts), selected_by and rank_all_access |
| ops/request_log | One attempt with run_id, ts, rate_group, source, logical_key, url_hash, status, attempt, bytes, latency_ms, outcome and error_class |
| ops/ingest_days | Append-only run_id, ts, project, date, source and status. Latest event per project and date drives catch-up |
| ops/gap_events | run_id, ts, dataset, project, date, event, attempt and next_retry_at. Fold in time order to derive open, persistent or closed |
| ops/dq_results | One check with run_id, ts, check, project, date, subject, severity, passed, observed, threshold and details |

The adjacent `_source.json` records url, bytes, sha256, last_modified, content_length,
parser_version, run_id, rows_project_total, rows_malformed, rows_bad_utf8,
rows_hourly_mismatch and views_user_total. The digest describes the downloaded file.
The run counter `dump_bytes_downloaded` measures transfer volume in bytes.

## Warehouse and publication

| File (without .parquet) | Grain | Fields and interpretation |
|---|---|---|
| silver/pageviews_daily | title, date | views (observed integer), requested_at (UTC), run_id. Newest request wins, then descending run ID. |
| state/slugs | qid | slug. Includes retired QIDs so their URLs remain reserved. |
| gold/dim_topic | qid | slug, title, label, category key, former_titles (list), first_date (first primary observation or null), wiki_url |
| gold/fct_topic_daily | qid, date | views (nullable sum across titles), ending at the latest complete date |
| gold/agg_topic_period | qid, grain, start | week or month, observed views sum (null if none), complete (boolean) |
| gold/agg_topic_stats | qid | latest_views, curr_7d, prev_7d, curr_30d, prev_30d, yoy_30d, pct_1d, pct_7d, pct_30d, pct_yoy, delta_7d, peak_views, peak_date, avg_daily, rank_all, rank_category, trending, gainers, losers |

Changes are fractional ratios. Ranks and list positions are one-based and nullable.
See [Methodology](METHODOLOGY.md) for eligibility. With a restored local lake, run
`wikitrends transform`, `wikitrends validate`, then `wikitrends export`. The default export
is `.export/data/v1/`. Use `--allow-shrink` on transform or validate only after reviewing
a drop exceeding 10% against the latest successful transform. This flag leaves all other
checks in place. Restore `state/` and `ops/runs/` alongside bronze before a rebuild.

The [version 1 contracts](schemas/) describe `index.json` (including 30 daily sparkline
values, left-padded with null), `home.json` (ordered slugs), `topics/{slug}.json` (daily
arrays begin at start, with one element per day, plus week and month records), and
`meta/freshness.json` (latest complete date, UTC generation time, run ID, Git SHA, topic
and missing-topic counts). A topic with no observations by the cutoff has a null daily
start, empty history and null ranks.

## V2 weekly discovery and ingestion (Spec 08)

The weekly CLI uses `.cache/weekly-v2/`. Local releases under `v2-snapshots/` have
`v2lake-` tags. The `latest` file identifies the promoted `exports/<snapshot_id>/`
directory. Dates are UTC. The [V2 JSON contracts](schemas/v2/) use `schema_version: 1`.

| Snapshot path | Grain and fields |
| --- | --- |
| `bronze/top_day/<date>.json.gz` | One stored or missing day. Includes HTTP status, attempts, request time, run ID, row count and payload. A missing day contributes no rows. |
| `bronze/rejected/<date>.json.gz` | A rejected day with its invalid payload for inspection. |
| `silver/v2_observations/<monday>.json.gz` | One observation per date and normalized title. Keeps source rank, views, source run ID, duplicate flag and exclusion reason. |
| `gold/v2_weeks/<monday>.json` | Week boundaries, status, observed, missing and delayed dates, revision, publication time, leaderboard count, run ID and Git SHA. |
| `export/meta/weeks.json` | Index of up to 54 published weeks with dates, revisions, relative board paths, latest week and withheld weeks. |
| `export/weeks/<monday>-r<revision>.json` | A board contains a week record and up to 1,000 leaderboard records. |

Each leaderboard record identifies the source title by `article_id`. Resolution adds
`page_id`, `canonical_title` and `resolution_status`. An unresolved title retains its
source name and has a null page ID. `observed_views`, `observed_days`, `best_daily_rank`
and `avg_daily_rank` cover only daily appearances. `rank_delta` is previous rank minus
current rank when both are known. Movement, streaks and flags follow the
[weekly methodology](METHODOLOGY.md#v2-weekly-discovery-and-ingestion-spec-08).

Local `ops/runs/<run_id>.json` files record request and retry counts, day outcomes,
published weeks, records and uploaded bytes, stop reason, elapsed seconds and sampled
peak resident memory in bytes. Raw and cleaned history spans up to 62 weeks.
