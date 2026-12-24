# Data Dictionary

Only datasets that exist are documented. Silver and gold tables are added by Specs 02–04; from
Spec 03 on, this file is generated from dbt `schema.yml` descriptions so it cannot drift from the
models.

## Lake layout

| Prefix | Layer | Written by |
|---|---|---|
| `bronze/` | Raw responses and dump extracts | Spec 02 |
| `silver/` | Typed, deduplicated facts and dimensions | Spec 03 |
| `gold/` | Analytics | Specs 03–04 |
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
