# Design Document — Spec 02: Wikimedia Ingestion

Revision 2, 2026-12-24. Implements [requirements.md](requirements.md). Source facts and their
verification status: [DATA_SOURCES.md](../../../../DATA_SOURCES.md). Labels used here:
**[Measured]** (observed by us, with date), **[Documented]** (official docs), **[Estimate]**
(calculation from the inputs shown), **[Hypothesis]** (to be verified by the study in Req. 9).

## Overview

Ingestion turns Wikimedia sources into an append-only bronze layer with one record per Logical_Key,
full provenance and an index, then checkpoints it as a snapshot. It has two modes:

- **Backfill** (manual, resumable): per-article full history for tracked titles, top-list history
  2015-07-01 → today, metadata and seeding.
- **Daily** (scheduled, catch-up): for every Target_Date, tracked titles from the primary source
  (per the Source_Decision), the Wikipedia-wide top-N from the Daily_Dump, top-API lists, gap
  retries and bounded metadata refresh.

Key decisions:

| #   | Decision                                                                                                                                                             | Why                                                                                                                                                                             |
| --- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| K1  | **Per-article API is the default daily source for tracked titles; the Daily_Dump becomes primary only if the pre-registered reconciliation criteria pass (Req. 10)** | Owner requirement A. Switching silently could change every statistic                                                                                                            |
| K2  | Daily_Dump is always used for the Wikipedia-wide top-N, regardless of K1                                                                                             | The top API has verified gaps and caps at 1,000; the dump is complete and costs one file per day for all languages                                                              |
| K3  | One limiter per **Rate_Group**, not per host                                                                                                                         | Wikimedia limits apply per client across all API hosts [Documented]; per-host limiters would allow 3× the intended rate                                                         |
| K4  | Bronze = small number of large batch files + a Logical_Key index                                                                                                     | GitHub Releases: ≤ 1,000 assets per release [Documented]; one file per request would exceed it in one backfill                                                                  |
| K5  | Ops tables append one file per run and compact monthly                                                                                                               | Append-only is crash-safe and idempotent; compaction keeps file counts bounded                                                                                                  |
| K6  | Snapshot publish gains **carry-forward**                                                                                                                             | Runs restore only what they need; without carry-forward a partial restore would silently drop the rest of the lake from the next snapshot (see Architecture review, finding R2) |
| K7  | Dump extraction: Python streaming decompress + byte-prefix filter → temp TSV → DuckDB SQL                                                                            | Constant memory regardless of file size; selection and validation in SQL; no new dependency                                                                                     |
| K8  | Hourly `pageviews/` dumps and monthly dumps are not used in this spec                                                                                                | `pageview_complete` daily files already contain hourly counts per row [Documented]; monthly files (~3.9 GB) are for later gap repair                                            |

## Architecture

```mermaid
flowchart LR
  subgraph WM[Wikimedia]
    PA[per-article API]
    TOP[top API]
    AGG[aggregate API]
    DUMP[pageview_complete daily dump]
    MW[MediaWiki Action API]
    WD[Wikidata API + WDQS]
  end

  subgraph CL[WikimediaClient]
    RGA[Rate_Group wikimedia_api<br/>60/min, 1 at a time]
    RGD[Rate_Group wikimedia_dumps<br/>≤ 2 connections, streaming + Range resume]
  end

  PA & TOP & AGG & MW & WD --- RGA
  DUMP --- RGD

  subgraph ING[Ingestion_Pipeline]
    C1[Pageviews_API_Connector]
    C2[Top_API_Connector]
    C3[Dump_Connector]
    C4[Metadata_Connector]
    C5[Wikidata_Connector / Seeding]
    V[Ingest_Validator]
    BW[Bronze_Writer + index]
    OPS[(ops: request_log, gap_events,<br/>dq_results, runs)]
  end

  RGA --> C1 & C2 & C4 & C5
  RGD --> C3
  C1 & C2 & C3 & C4 & C5 --> V --> BW
  V -- reject --> RJ[(bronze/rejected)]
  BW --> LAKE[(working lake bronze/)]
  CL --> OPS
  LAKE & OPS --> SNAP[SnapshotStore.publish<br/>carry-forward]
  SNAP --> GHR[(GitHub Releases)]
  GHR -- partial restore --> LAKE
```

### Daily run sequence

```mermaid
sequenceDiagram
  participant GA as GitHub Actions (cron slot)
  participant SS as SnapshotStore
  participant IP as ingest daily
  participant WM as Wikimedia
  GA->>SS: restore prefixes bronze/_index, ops/, recent dump extracts
  GA->>IP: wikitrends ingest daily [--final-attempt]
  IP->>WM: HEAD dump URLs (yesterday, back ≤ 3 days)
  IP->>IP: Target_Dates = (last ingested, Latest_Available] capped at 14
  alt no Target_Dates
    IP-->>GA: exit 0, nothing new (no checkpoint)
  else
    loop each Target_Date
      IP->>WM: stream daily dump → extract tracked + top-N
      IP->>WM: per-article API for tracked titles (if API is primary)
      IP->>WM: top API list; aggregate API total
      IP->>IP: Ingest_Validator (fail date → rejected/, keep old data)
    end
    IP->>WM: due gap retries (≤ 50), new-title metadata (≤ 500)
    IP->>IP: write index, ops files, prune old extracts
    GA->>SS: publish (carry-forward)
  end
```

Cron slots 03:40/06:40/10:40/16:40 UTC follow the measured dump publication times (usually
02:55–03:30 UTC on D+1, outliers at 11:14 and 15:47 [Measured, Dec 2026 listing]). Only the 16:40
slot may fall back to the other source.

### Data flow inside the Dump_Connector

```mermaid
flowchart LR
  A[HTTP stream<br/>Range-resumable] --> B[temp .bz2<br/>SHA-256 while writing]
  B --> C[bz2 multistream decompress<br/>1 MiB chunks]
  C --> D{line starts with<br/>configured wiki code?}
  D -- no --> X[skip]
  D -- yes --> E[UTF-8 check,<br/>normalize to 7 columns]
  E --> F[temp TSV per project]
  F --> G[DuckDB read_csv]
  G --> H[validation counts:<br/>malformed, utf-8, hourly≠total]
  G --> I[select: tracked titles ∪ top-N main ns]
  I --> J[extract.parquet + _source.json]
```

Memory stays bounded because only one chunk is in Python memory and DuckDB spills to disk.
DuckDB's `memory_limit` is set from `ingest.max_memory_mb`.

## Components and Interfaces

All new code lives in `pipeline/src/wikitrends/`. Interfaces are given as signatures; Codex may
adjust private details but not these contracts.

### HTTP (`http/`, extends commit `c69dc11`)

```python
RATE_GROUPS: dict[str, tuple[str, ...]]  # from config: ingest.rate_groups

class WikimediaClient:
    def get(self, url: str, *, logical_key: str, source: str, immutable: bool = False) -> Result
    def head(self, url: str, *, logical_key: str, source: str) -> Result
    def download(self, url: str, dest: Path, *, logical_key: str, max_resumes: int = 3) -> Download
    # Download(path, bytes, sha256, last_modified, content_length)
```

- Limiter lookup by Rate_Group (host → group via suffix match). Unknown hosts raise `ConfigError`
  so no Wikimedia host can bypass pacing.
- Every attempt appends a `RequestLogRow` to an in-memory buffer flushed by `ops.request_log`.
- `immutable` cache: only when the date range ends before `today − 2` (Req. 1.6); 404s never
  cached. Cache root `.cache/http/` (git-ignored, not in snapshots).

### Connectors (`sources/`)

| Module             | Main function                                                                                                          | Returns                                                              |
| ------------------ | ---------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------- |
| `pageviews_api.py` | `fetch_history(project, title, start, end, agent) -> SourceRecord`                                                     | record with outcome `stored`/`no_data`/`contract_violation`/`failed` |
| `top_api.py`       | `fetch_day(project, date) -> SourceRecord` and gap events                                                              | same                                                                 |
| `aggregate_api.py` | `fetch_total(project, date) -> int \| None`                                                                            | used by Ingest_Validator (Req. 14.3)                                 |
| `dumps.py`         | `probe_latest(project_date_guess) -> date \| None`; `extract_day(date, projects, tracked, top_n) -> DumpExtractResult` | extract paths, counts, provenance                                    |
| `mediawiki.py`     | `resolve(project, titles) -> list[PageInfo]`; `redirects_to(project, title)`; `namespaces(project)`                    |                                                                      |
| `wikidata.py`      | `entities(qids) -> list[Entity]`; `wdqs(query) -> list[dict]`                                                          |                                                                      |
| `titles.py`        | `title_key(project, raw, case_rule)`; `encode_path_title(raw)`; `is_main_namespace(title, ns)`                         | pure functions                                                       |

### Bronze and ops (`bronze/`, `ops/`)

```python
class BronzeWriter:
    def add(self, record: SourceRecord) -> None        # buffers; rolls a batch at batch_max_records
    def write_extract(self, project, date, parquet: Path, provenance: DumpProvenance) -> None
    def flush(self) -> list[str]                        # returns lake keys written
class BronzeIndex:
    def has(self, source, project, logical_key) -> bool
    def update(self, rows: list[IndexRow]) -> None; def save(self) -> None   # atomic rewrite
class GapLedger:
    def append(self, event: GapEvent) -> None
    def state(self) -> dict[GapKey, GapState]           # pure fold over all events
    def due(self, now, limit) -> list[GapKey]
```

### Orchestration (`ingest/`)

| Module        | Responsibility                                                                             |
| ------------- | ------------------------------------------------------------------------------------------ |
| `plan.py`     | Pure: `target_dates(last_ingested, latest_available, cap)`, backfill work lists, chunking  |
| `backfill.py` | Loop over chunks; checkpoint every `checkpoint_minutes`; stop before `max_runtime_minutes` |
| `daily.py`    | Daily sequence above; source routing from Source_Decision                                  |
| `seeding.py`  | WDQS seeds + discovery + YAML overrides → candidate list with reasons                      |
| `validate.py` | Ingest_Validator rules (Req. 14)                                                           |
| `decision.py` | Load/validate `config/source_decision.yaml`; decision rule as a pure function (Req. 10.1)  |

### Snapshot change (Spec 01 code, `snapshots/store.py`)

```python
def publish(..., carry_forward: bool = False, delete_paths: Iterable[str] = ()) -> PublishResult
```

With `carry_forward=True`, parent entries whose paths are not present locally are copied into the
new manifest unchanged (same `sha256`, `stored_in`), except paths in `delete_paths`. Local files
override parent entries. The "unchanged" short-circuit compares the merged manifest. Default
`False` keeps Spec 01 behavior.

### CLI additions

```
wikitrends ingest daily [--project P] [--final-attempt] [--budget N]
wikitrends ingest seed [--project P]
wikitrends backfill --source {per_article|top|metadata} [--from D] [--to D] [--topics FILE] [--project P] [--refresh]
wikitrends ops compact [--month YYYY-MM]
wikitrends study reconcile --sample FILE --dates FILE   # Req. 9 (live; manual)
```

Replaces the Spec 01 placeholders `ingest` and `backfill`.

### Configuration (`config/pipeline.yaml`, new `ingest` section)

```yaml
ingest:
  projects: [en.wikipedia]
  agent: user
  rate_groups:
    wikimedia_api: [wikimedia.org, wikipedia.org, wikidata.org]
    wikimedia_dumps: [dumps.wikimedia.org]
  dump_top_n: 5000
  batch_max_records: 500
  checkpoint_minutes: 30
  max_runtime_minutes: 300
  max_catchup_days: 14
  max_memory_mb: 1536
  bronze_dump_retention_days: 30
  redirect_share_min: 0.01
  volume_tolerance: 0.30
  single_title_share_flag: 0.05
  daily_request_budget: 6000
```

New config files: `config/categories.yaml` (category → Wikidata classes, caps; owner review),
`config/topics/*.yaml` (additions/removals/overrides), `config/exclusions.yaml` (title prefixes
and titles for non-article and known automated pages), `config/known_anomalies.yaml`,
`config/source_decision.yaml` (absent until the study passes).

## Data Models

### Logical keys

```
pageviews_api | <project> | <agent> | <title_key> | <YYYYMMDD start> | <YYYYMMDD end>
top_api       | <project> | all-access | <YYYY-MM-DD>
aggregate_api | <project> | <agent> | <YYYY-MM-DD>
dump_daily    | <project> | <YYYY-MM-DD>
mediawiki     | <project> | <query kind> | <sha256 of sorted titles>[:16]
wikidata      | <sha256 of sorted qids>[:16]
```

Daily per-article requests use a 3-day window ending at the Target_Date, so a missed day is
refetched by the next run without a separate request.

### Bronze API record (NDJSON line, `schema_version: 1`)

| Field            | Type                  | Notes                                                                |
| ---------------- | --------------------- | -------------------------------------------------------------------- |
| `schema_version` | int                   | 1                                                                    |
| `source`         | str                   | `pageviews_api`, `top_api`, `aggregate_api`, `mediawiki`, `wikidata` |
| `logical_key`    | str                   | as above                                                             |
| `project`        | str \| null           |                                                                      |
| `url`            | str                   | without credentials                                                  |
| `status`         | int                   | HTTP status of the final attempt                                     |
| `outcome`        | str                   | `stored`, `no_data`, `contract_violation`, `failed`                  |
| `requested_at`   | str                   | ISO-8601 UTC                                                         |
| `attempts`       | int                   |                                                                      |
| `latency_ms`     | int                   | final attempt                                                        |
| `run_id`         | str                   |                                                                      |
| `body`           | object \| str \| null | raw JSON body unchanged; text for non-JSON errors; null for 404      |

### Dump extract (`extract.parquet`, `schema_version: 1`)

| Column            | Type         | Notes                                                         |
| ----------------- | ------------ | ------------------------------------------------------------- |
| `project`         | VARCHAR      | e.g. `en.wikipedia`                                           |
| `date`            | DATE         | UTC day                                                       |
| `title_raw`       | VARCHAR      | as in the dump                                                |
| `title_key`       | VARCHAR      | normalized (Req. 7.4)                                         |
| `page_id`         | BIGINT NULL  | `null` in source → NULL                                       |
| `access_method`   | VARCHAR      | `desktop`, `mobile-web`, `mobile-app`                         |
| `daily_total`     | BIGINT       | ≥ 0                                                           |
| `hourly`          | INTEGER[24]  | hour 0–23 UTC, missing letters = 0                            |
| `selected_by`     | VARCHAR      | `tracked`, `top_n`, `both`                                    |
| `rank_all_access` | INTEGER NULL | rank by summed views among main-namespace titles (top-N only) |
| `main_namespace`  | BOOLEAN      | from siteinfo namespaces                                      |

Sorted by `(title_key, access_method)` and written with zstd so reruns are byte-identical.

`_source.json`: `{schema_version, url, bytes, sha256, last_modified, content_length, parser_version, run_id, rows_project_total, rows_malformed, rows_bad_utf8, rows_hourly_mismatch, views_user_total}`.

### Ops tables

| Table                                        | Grain           | Columns                                                                                                         |
| -------------------------------------------- | --------------- | --------------------------------------------------------------------------------------------------------------- |
| `ops/request_log`                            | attempt         | run_id, ts, rate_group, source, logical_key, url_hash, status, attempt, bytes, latency_ms, outcome, error_class |
| `ops/gap_events`                             | event           | run_id, ts, dataset, project, date, event (`gap_opened`/`gap_attempt`/`gap_closed`), attempt, next_retry_at     |
| `ops/dq_results`                             | check × subject | run_id, ts, check, project, date, subject, severity, passed, observed, threshold, details                       |
| `bronze/_index/<source>/project=<p>.parquet` | logical key     | logical_key, outcome, object_key, line, run_id, stored_at                                                       |

Gap state fold: per `(dataset, project, date)` the last event wins; `persistent` when the count of
failed requests (`gap_opened` plus `gap_attempt`) ≥ 5 without a later `gap_closed`,
as required by 4.4 and Property 5. Counting retries alone would delay persistence by one request.

### Lake layout added by this spec

```
bronze/
  _index/<source>/project=<p>.parquet
  pageviews_api/project=<p>/batch=<run_id>-<seq>.ndjson.gz     → month=<YYYY-MM>.ndjson.gz after compaction
  top_api/project=<p>/batch=...                                (same)
  aggregate_api/project=<p>/batch=...
  mediawiki/project=<p>/batch=...
  wikidata/batch=...
  seeds/run=<run_id>/candidates.parquet
  dump_daily/project=<p>/date=<YYYY-MM-DD>/{extract.parquet,_source.json}   (rolling 30 days)
  rejected/<source>/run=<run_id>/...
ops/{runs,request_log,gap_events,dq_results}/run=<run_id>.parquet  → month=<YYYY-MM>.parquet
```

Dates in `month=` refer to the record's ingestion month, not the data's date, so compaction never
rewrites closed months.

### Source decision (`config/source_decision.yaml`)

```yaml
schema_version: 1
primary_daily_source: dump_daily # or pageviews_api
decided_on: 2027-01-05
study_commit: <sha>
report: docs/benchmarks/dump-api-reconciliation.md
measured:
  {
    exact_match_share: ...,
    p99_rel_diff: ...,
    bias_overall: ...,
    bias_max_stratum: ...,
    redirect_behavior: ...,
  }
```

## Reconciliation study (Req. 9, 10)

**Questions it answers:** whether the `-user` dump equals API `agent=user`; whether the sum of the
three access methods equals API `all-access`; whether day boundaries match (both claim UTC);
whether zero-view days are omitted by the API; whether redirect views appear under the redirect
title; whether `page_id` survives renames; whether one page appears under several title spellings.

**Sample (seeded, committed as `research/reconcile/sample.yaml`):**

| Stratum                  | n        | Selection                                                                                     |
| ------------------------ | -------- | --------------------------------------------------------------------------------------------- |
| High (≥ 10,000/day)      | 25       | random from the dump's top 1,000 on the most recent study date                                |
| Medium (100–9,999)       | 30       | random rank band in the dump                                                                  |
| Low (1–99)               | 25       | random from the long tail, main namespace only                                                |
| Renamed / redirect pairs | 10 pairs | Facebook,\_Inc./Meta_Platforms plus 9 from the Action API redirect list of high-traffic pages |
| Non-ASCII titles         | 10       | en titles with diacritics, CJK and RTL characters                                             |
| ja.wikipedia             | 10       | mixed traffic                                                                                 |

**Dates:** 7 consecutive recent days; 2026-11-30 and 2026-12-01 (month boundary); 2026-03-08 and
2026-03-29 (US and EU DST changes); 2020-04-15 (after automated-agent introduction); 2021-10-27,
28, 29 (rename). 15 dates before removing overlaps.

**Cost [Estimate]:** Up to 15 dump files × ~500 MB = ~7.5 GB download, streamed and deleted. API:
~130 titles × 1 range request each per date cluster ≈ 600 requests ≈ 10 min at 60/min. Runs
in GitHub Actions or locally; it is a one-off manual workflow (`study.yml`), not daily.

**Metrics:** per stratum and overall, for pairs with API views ≥ 10: exact match share, median and
p99 of `|dump − api| / max(api, 1)`, aggregate bias `Σ dump / Σ api − 1`. Hourly comparison
uses the API `hourly` granularity for 5 titles on 2 dates.

**Decision rule (pre-registered, Req. 10.1):** dump becomes primary for tracked titles only if
exact ≥ 99.0 %, p99 ≤ 1.0 %, |bias| ≤ 0.1 % overall and ≤ 0.5 % per stratum, and redirect
behavior is determined. Otherwise API stays primary. The thresholds are fixed before data is
collected; changing them later requires a documented reason and owner approval.

**Why these thresholds:** both sources claim to be derived from the same pageview definition, so
any systematic difference indicates different processing (agent classification, late data,
redirect attribution). A 1 % tolerance on the p99 is far below the day-to-day noise that Spec 04
metrics react to (growth thresholds are tens of percent), so a source passing it cannot change a
published ranking materially.

## Error Handling

| Condition              | Detection                   | Handling                                                           | Outcome recorded              |
| ---------------------- | --------------------------- | ------------------------------------------------------------------ | ----------------------------- |
| 429/503                | status                      | hold Retry-After, halve Rate_Group rate, retry                     | request_log, warning log      |
| 5xx, timeout, reset    | status/exception            | backoff 5 s × 2ⁿ, full jitter, cap 300 s, max 7 attempts           | `failed` after last           |
| Per-article 404        | status                      | no retry                                                           | `no_data`                     |
| Top 404                | status                      | gap event, delayed retries                                         | gap_events                    |
| Other 4xx              | status                      | no retry                                                           | `failed`                      |
| Unknown JSON fields    | contract                    | store unchanged, count                                             | metric + warning              |
| Contract violation     | Pydantic/validator          | `bronze/rejected/`                                                 | `contract_violation`          |
| Dump not published     | 404 on HEAD/GET             | skip date                                                          | `not_available`               |
| Truncated download     | byte count ≠ Content-Length | Range resume ×3                                                    | `incomplete_download`         |
| bz2 CRC/EOF error      | decompressor                | fail date, delete temp                                             | `corrupt_file`                |
| Validation failure     | Req. 14                     | keep previous data; rejected extract                               | dq_results                    |
| Budget exhausted       | client                      | checkpoint, exit 0                                                 | run status `budget_exhausted` |
| Runtime limit          | wall clock                  | checkpoint, exit 0                                                 | `time_limit`                  |
| Crash mid-run          | —                           | next run restores last checkpoint; index makes the redo idempotent | —                             |
| Snapshot publish fails | exception                   | previous valid snapshot stays latest (Spec 01)                     | job fails                     |

Errors in one Logical_Key never abort a run; errors that affect a whole date fail that date only;
configuration and storage errors fail the run.

## Recovery Strategy

- **Idempotency:** the bronze index is the single source of "already done"; every unit of work is
  keyed; extracts are replaced atomically per date; ops tables are append-only.
- **Checkpoints:** every 30 minutes and at the end; a crash loses at most 30 minutes of requests,
  which are redone (and mostly cached locally).
- **Missed days:** the next daily run catches up to 14 days; longer outages use `backfill`.
- **Fallback days:** replaced by the primary source when it becomes available (Req. 13.4).
- **Top-list gaps:** retried on 1 h/6 h/24 h/3 d/7 d; persistent gaps listed for later repair from
  dump-derived leaderboards.
- **Bad data accepted by mistake:** `snapshot rollback`, fix, re-run with `--refresh`.

## Performance and Storage Estimates

Measured inputs (Phase 0, 2026-12-24): daily `-user` dump 458–656 MB; Python bz2 decompress 12.8 MB/s
compressed on one laptop core; 5.3× expansion; ~78 bytes per decompressed line; residential
download 3.7 MB/s; per-article full history ≤ 641 KB raw (4,194 rows); top response ≈ 56 KB;
dumps server caps 3 connections per IP and enforces the UA policy [Documented 2026-12-24].

| Quantity                           | Value                                | Basis                                                                                 |
| ---------------------------------- | ------------------------------------ | ------------------------------------------------------------------------------------- |
| Lines per daily dump               | ~34 M                                | [Estimate] 500 MB × 5.3 / 78 B                                                        |
| Daily dump download (Actions)      | 2–10 min                             | [Estimate] runner bandwidth unknown; dumps server rate-limited                        |
| Decompress + filter                | 1–3 min                              | [Estimate] 40 s decompress at measured rate, plus line scan; runner CPU may be slower |
| DuckDB selection                   | < 1 min                              | [Estimate]                                                                            |
| Extract size                       | 0.5–1.5 MB/day/project               | [Estimate] ~25 k rows with 24 hourly ints, zstd                                       |
| Per-article backfill, 2,600 titles | ~45 min, 0.15–0.3 GB gzip            | [Estimate] 60/min; ≤ 641 KB raw each, gzip ~5–10×                                     |
| Top history backfill, 4,200 days   | ~75 min incl. retries, ~60 MB gzip   | [Estimate]                                                                            |
| Daily API work (API primary)       | ~2,600 requests ≈ 45 min             | [Estimate] 1.3 titles per topic                                                       |
| Daily API work (dump primary)      | ~50 requests ≈ 1 min + dump 5–15 min | [Estimate]                                                                            |
| Peak memory                        | ≤ 1.5 GB                             | budget (Req. 6.7), benchmark verification pending                                              |

**Storage growth (bronze + ops, English only) [Estimate]:**

| Horizon          | API-primary   | Dump-primary                                |
| ---------------- | ------------- | ------------------------------------------- |
| Initial backfill | 0.25–0.4 GB   | same                                        |
| +1 year          | +0.15–0.25 GB | +0.05 GB (+ 30-day rolling extracts ~45 MB) |
| 3 years          | 0.7–1.2 GB    | 0.4–0.6 GB                                  |
| 5 years          | 1.0–1.7 GB    | 0.5–0.8 GB                                  |

Each additional language adds roughly 30–60 % of the English API volume (smaller wikis) and no
extra dump download, because one file covers all projects.

**GitHub Releases:** no total size or bandwidth limit, < 2 GiB per asset, ≤ 1,000 assets per
release [Documented]. Dedup means a daily checkpoint uploads only new files (≤ 200 per Req. 11.6).
Restore cost is one API call per asset; after compaction the restored prefixes hold ≤ 400 files
(Req. 17.5). GITHUB_TOKEN's REST limit of 1,000 requests/hour per repository [Documented, verify
during task 12] is therefore not reached.

**GitHub Actions compute:** free and unlimited minutes on standard runners **only for public
repositories** [Documented]. On a private repository the Free plan includes $12/month of compute
(≈ 2,000 Linux minutes at $0.006/min; Windows $0.010/min) and **usage is blocked once used up when
no payment method is on file** [Documented, Phase 0]. Estimated monthly use on a private repo:

| Item                                          | API-primary                         | Dump-primary  |
| --------------------------------------------- | ----------------------------------- | ------------- |
| Daily ingest (1 real run + 3 no-op slots/day) | ~1,600 min                          | ~500 min      |
| CI (Linux + Windows matrix, ~10 pushes/week)  | ~400–600 min (Windows at 1.7× rate) | same          |
| **Total vs 2,000 included**                   | **over budget**                     | within budget |

This is the most consequential finding of the review (R1 below).

## Testing Strategy

No default test touches the network; all HTTP goes through `httpx.MockTransport` or fakes under
`pipeline/tests/fakes/`. Fixtures are labelled synthetic (generated) or captured (with date and
command); captured responses are trimmed to a few items.

| Level                                      | What                                                                                                                                                                                                                       | Where                                 |
| ------------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------- |
| Unit                                       | limiter, retry, Range resume, title functions, hourly decode, line parser, validators, decision rule, target-date planner, gap fold, seed merge                                                                            | `tests/unit/`                         |
| Property (Hypothesis, ≥ 100 examples each) | Properties 1–16 below                                                                                                                                                                                                      | `tests/property/`                     |
| Contract                                   | Pydantic models vs captured fixtures; schema fingerprint per bronze dataset (fails on unplanned change)                                                                                                                    | `tests/contracts/`                    |
| Integration                                | connectors end-to-end against fake Wikimedia; dump extraction on a synthetic multistream bz2 (~50 k lines, all edge cases); backfill crash/resume; daily catch-up and fallback; carry-forward publish with partial restore | `tests/integration/`                  |
| Data quality                               | each Req. 14 rule with a seeded-bad fixture that must fail and a good fixture that must pass                                                                                                                               | `tests/integration/test_ingest_dq.py` |
| Idempotency/replay                         | ingest same fixture twice → identical index and extract hashes                                                                                                                                                             | `tests/integration/`                  |
| Workflows                                  | actionlint; dry-run job with local backends                                                                                                                                                                                | CI                                    |
| Benchmark                                  | `benchmarks/bench_dump_extract.py` on one real daily dump (manual, records to docs/benchmarks)                                                                                                                             | manual                                |
| Live smoke (opt-in, `-m live`)             | one request per endpoint with the real UA; never in default CI                                                                                                                                                             | `tests/live/`                         |
| Platforms                                  | all tests on ubuntu-latest and windows-latest (CI matrix exists)                                                                                                                                                           | CI                                    |

## Correctness Properties

All properties use Hypothesis with at least 100 examples; each is one test named
`test_property_<n>_<slug>`.

### Property 1: Rate_Group pacing bound

For any sequence of requests to any hosts of one Rate_Group, any rate setting and any sequence of
429 penalties, no 60-second window of the fake clock contains more request starts than the
configured requests per minute.
**Validates: Requirements 1.2, 1.4**

### Property 2: Resumed download round trip

For any byte content and any set of interruption offsets, a download that resumes with `Range`
produces a file whose bytes and SHA-256 equal the original content.
**Validates: Requirements 1.8**

### Property 3: Title encoding round trip

For any Unicode title, decoding the percent-encoded path segment produced by `encode_path_title`
returns the original title and the segment contains no `/`, `?` or `#`.
**Validates: Requirements 3.1**

### Property 4: Contract validation rejects every mutated payload

For any valid per-article or top-list payload and any single mutation (wrong article, project,
agent, date, negative or non-integer views, duplicate title, more than 1,000 articles, rank order
violation), validation rejects the mutated payload and accepts the unmutated one.
**Validates: Requirements 3.5, 14.4, 14.5**

### Property 5: Gap ledger fold

For any sequence of 404/200 outcomes for one dataset date, the folded state is `closed` iff the
last outcome is 200, `persistent` iff there are ≥ 5 failed attempts and no later success, and
`next_retry_at` follows the 1 h/6 h/24 h/3 d/7 d schedule by attempt number.
**Validates: Requirements 4.2, 4.3, 4.4**

### Property 6: Multistream bz2 integrity

For any content split into any number of bz2 streams, decompression yields the concatenated
content; a truncated member reports `corrupt_file`. Truncation exactly on a member boundary leaves a valid prefix, so check the expected transfer length or checksum as well.
**Validates: Requirements 5.3**

### Property 7: Dump line round trip

For any generated row (with or without `page_id`, any Unicode title, any 24 hourly counts),
formatting it in dump syntax and parsing it returns the same fields, and the decoded hourly
values sum to the daily total.
**Validates: Requirements 6.1, 6.2**

### Property 8: Extraction equals reference model

For any generated set of dump rows (multiple projects, invalid UTF-8 rows, non-main namespaces,
ties), the extract equals a pure-Python reference: rows of configured projects whose title is
tracked, or whose title is among the top N main-namespace titles by summed views (ties broken by
`title_key`), one row per access method; dropped-row counts match.
**Validates: Requirements 6.3, 6.4, 6.5**

### Property 9: Deterministic extraction

For any generated dump input, extracting it twice produces extracts with identical content hashes.
**Validates: Requirements 6.6**

### Property 10: title_key idempotence

For any string and case rule, `title_key(title_key(x)) == title_key(x)`, and the result contains
no spaces.
**Validates: Requirements 7.4**

### Property 11: Seed merge

For any sets of Wikidata seeds, discovery candidates, additions and removals, the merged list
contains no removed topic, contains every addition, has no duplicate QIDs, and every entry has at
least one inclusion reason.
**Validates: Requirements 8.3**

### Property 12: Interrupted backfill confluence

For any work list, batch size and crash point (including during index save and snapshot publish),
restarting until completion yields the same set of stored Logical_Keys as an uninterrupted run,
with no Logical_Key stored twice and no batch above `batch_max_records`.
**Validates: Requirements 11.1, 11.3, 12.3**

### Property 13: Target dates

Return the oldest missing primary successes from the first recorded date through the latest
available date, including holes and fallback days, up to the cap. With no history return only the latest.
**Validates: Requirements 13.1**

### Property 14: Validation never removes data

For any extract, the Ingest_Validator's output rows equal its input rows; only flags and results
are added.
**Validates: Requirements 14.6**

### Property 15: Compaction preserves rows

For any set of per-run ops files or bronze batches within a month, the compacted file contains
exactly the multiset of input rows (records), and the bronze index resolves every Logical_Key to a
record with identical content.
**Validates: Requirements 15.2**

### Property 16: Carry-forward manifest

For any parent manifest, local file set and deletion set, the carry-forward manifest's paths equal
(parent paths − deleted) ∪ local paths; carried entries keep their `sha256` and `stored_in`;
local files override parent entries.
**Validates: Requirements 17.1, 17.2, 17.3**

Requirements not covered by a property are covered by the example, integration and smoke tests
above (UI-free configuration and workflow requirements 16.x and 17.4 by actionlint and a dry-run
workflow job; 9.x by the manual study; 6.7 by the benchmark).

## Technical Tradeoffs

| Choice                                 | Alternative                  | Why chosen                                                                                                                 |
| -------------------------------------- | ---------------------------- | -------------------------------------------------------------------------------------------------------------------------- |
| API-primary until proven               | Dump-primary immediately     | Owner requirement A; avoids an unmeasured methodology change                                                               |
| Batch NDJSON.gz + index                | One file per request         | GitHub asset limit; restore speed                                                                                          |
| Python stream + DuckDB on temp TSV     | Pure Python dict aggregation | Pure Python needs ~1 GB+ for ~4 M en titles [Estimate]; DuckDB spills                                                      |
| Python bz2                             | `lbzip2` subprocess          | No system dependency, works on Windows; `lbzip2` stays an optional speed-up if the benchmark shows decompression dominates |
| Ingestion-month partitioning of bronze | Data-date partitioning       | Closed months never change; compaction is a one-time merge                                                                 |
| 3-day request window for daily API     | 1-day                        | Self-heals one or two missed days with no extra requests                                                                   |
| Monthly compaction                     | Never compact                | Keeps restores under API limits for years                                                                                  |

## Risks and Mitigations

| Risk                                                                  | Likelihood            | Impact        | Mitigation                                                                                        |
| --------------------------------------------------------------------- | --------------------- | ------------- | ------------------------------------------------------------------------------------------------- |
| Private repo exhausts free Actions minutes; scheduled ingestion stops | High (API-primary)    | High          | Decision D-S1: make repo public, or accept dump-primary dependence; budget counters in `ops/runs` |
| User-Agent contact unreachable (private repo URL)                     | Certain while private | High (policy) | Decision D-S2: public repo or a dedicated project mailbox; live runs blocked until resolved       |
| Reconciliation fails                                                  | Medium                | Medium        | Design already handles API-primary; cost is compute time only                                     |
| Rate limits tighten                                                   | Medium                | High          | Rate groups, budgets, dumps for volume                                                            |
| Dumps server throttles runners                                        | Medium                | Medium        | ≤ 2 connections, Range resume, four cron slots                                                    |
| Dump format change                                                    | Low                   | High          | Parser version in provenance, malformed-share gate, contract tests                                |
| Title-set errors (wrong redirects)                                    | Medium                | Medium        | Material-redirect threshold from measured views; Spec 03 conflict tests                           |
| Large spike mistaken for error                                        | Medium                | High          | Validators never drop rows for magnitude; only structural/volume checks fail dates                |

## Architecture review (independent, 2026-12-24)

Findings on the existing (Spec 01) architecture and code. Only findings with evidence are listed.

| ID  | Severity     | Finding                                                                                                                                                          | Evidence                                                                                                                                                                                                                                   | Recommendation                                                                                                       |
| --- | ------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | -------------------------------------------------------------------------------------------------------------------- |
| R1  | **Critical** | A private repository makes $0 automated ingestion unreliable                                                                                                     | GitHub docs: standard runners are free only for public repos; Free plan includes $12/month for private repos and blocks usage when exhausted without a payment method. Estimates above: API-primary daily ingestion ≈ 1,600 min/month + CI | Owner decision D-S1. Spec 02 workflows record minutes per run so the real figure replaces the estimate within a week |
| R2  | **High**     | `SnapshotStore.publish` builds the manifest only from local files, so a partial restore followed by publish silently drops every file not restored               | `store.py` `_scan` → `entries`; there is no merge with the parent manifest                                                                                                                                                                 | Implemented by Req. 17 (carry-forward), task 1                                                                       |
| R3  | **High**     | User-Agent contact is the private repository URL, which is not a working contact method                                                                          | `config/pipeline.yaml` contact; Wikimedia UA policy requires contact information                                                                                                                                                           | Owner decision D-S2; the live smoke test and study must not run until resolved                                       |
| R4  | **Medium**   | Limiters are keyed by host; Wikimedia limits apply per client across all sites                                                                                   | `client.py` `limiter(host)`; rate-limit docs "apply across all sites"                                                                                                                                                                      | Req. 1.4 Rate_Groups, task 2                                                                                         |
| R5  | **Medium**   | Unbounded file growth: one Parquet per run in `ops/runs` (4 slots/day ≈ 1,460 files/year) and per-run bronze batches                                             | Spec 01 metrics design; GitHub 1,000-asset limit per release and one API call per restored asset                                                                                                                                           | Req. 15.2 compaction, Req. 17.5 bound                                                                                |
| R6  | **Medium**   | Snapshots target `LeonDes7/WikiTrends-data`, which does not exist; Actions' `GITHUB_TOKEN` cannot write releases to another repository, so a PAT would be needed | `config/pipeline.yaml`; GitHub token scope is the workflow's repository                                                                                                                                                                    | Decision D-S3: use the same repository for snapshots while private (least privilege, no extra secret)                |
| R7  | Low          | `BudgetExhaustedError` has exit code 0 but the CLI logs it as `command_failed` at error level                                                                    | `cli.py` `main`                                                                                                                                                                                                                            | Log at info as `budget_exhausted` (task 2)                                                                           |
| R8  | Low          | The HTTP cache directory is not git-ignored                                                                                                                      | `.gitignore` lists `.lake/`, `.snapshots/` only                                                                                                                                                                                            | Add `.cache/` (task 2)                                                                                               |
| R9  | Low          | `DATA_SOURCES.md` lacks the dumps server policy                                                                                                                  | dumps.wikimedia.org front page, 2026-12-24: UA policy enforced, rate limited, 3 connections per IP                                                                                                                                         | Add it (done in this revision)                                                                                       |

No change is recommended to the medallion layout, DuckDB/dbt choice, static publishing or the
snapshot format itself.

## Revision 3 — Task 6 review resolutions

These rules override earlier diagrams and examples.
- Manual dispatch only. Active cron would immediately consume private CI minutes.
- To break the redirect selection cycle, retain every listed redirect in extracts before applying the seven-day materiality threshold. Seeds at
  `bronze/seeds/run=<run_id>/candidates.parquet` contain schema_version INTEGER, project, qid,
  title, category and reason VARCHAR, plus redirects, former_titles and material_redirects VARCHAR[].
  For each project use the latest seed file. Track the primary, former titles and material redirects.
- Append `ops/ingest_days/run=<run_id>.parquet` (run_id VARCHAR, ts TIMESTAMPTZ, project VARCHAR,
  date DATE, source VARCHAR, status VARCHAR). Property 13 closes holes that a single watermark misses.
- Per-date validation failures retain prior data, log rejection and continue. Publish safe results before
  exit 4. Unexpected, storage and configuration failures must not advance a snapshot.
- Restore closed month batches before daily compaction. Include every merged or expired key in
  delete_paths to prevent resurrection. Expire rejected objects after 30 days.
- Skip volume checks until seven prior days exist. Aggregate differences are warnings until the study
  confirms comparable totals. Persist only url_hash in the operational log to avoid retaining queries.
- Dump staging uses tab separation with quoting and escaping disabled to preserve literal quotes.
- Bound uncompressed batch bytes as well as record count. Only per-article no_data is terminal.
