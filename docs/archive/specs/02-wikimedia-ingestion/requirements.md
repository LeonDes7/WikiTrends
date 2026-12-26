# Requirements Document

## Introduction

Spec 02 (Wikimedia ingestion) collects pageview data and topic metadata from Wikimedia into the
bronze layer of the working lake: compliantly, resumably, idempotently and with recorded
provenance. It also defines and runs the dump-versus-API reconciliation study that must pass
before the daily dump becomes the primary daily source (owner requirement A).

Revision 2, 2026-12-24. Revision 1 (Phase 0) remains the basis; this revision adds rate-limit
grouping across Wikimedia hosts, chunked bronze batches (GitHub Releases' 1,000-asset limit),
append-only ops tables with compaction, a pre-registered reconciliation protocol, a source
selection decision, ingestion data-quality rules and the ingestion workflows.

Already implemented (commit `c69dc11`): the Wikimedia HTTP client (Requirement 1.1–1.7 except
1.4 and 1.8). Facts this spec relies on are in `DATA_SOURCES.md`; anything marked [Hypothesis]
there is verified by the study (Requirement 9) before dependent behavior becomes the default.

Dependencies: Spec 01 (config, logging, lake, snapshots, run metrics). Blocks: Specs 03 and 04.
Out of scope: silver/gold models (Spec 03), metric formulas (Spec 04), publishing (Spec 05),
deployment, alerting and the full daily orchestration with site deploy (Spec 12).

## Glossary

- **Ingestion_Pipeline**: the `wikitrends ingest` and `wikitrends backfill` commands and the code
  they call.
- **Wikimedia_Client**: `wikitrends.http.WikimediaClient`, the only component allowed to send HTTP
  requests to Wikimedia hosts.
- **Rate_Group**: a set of hosts that share one request budget and one pacing limiter.
  `wikimedia_api` = wikimedia.org, \*.wikipedia.org, www.wikidata.org, query.wikidata.org;
  `wikimedia_dumps` = dumps.wikimedia.org.
- **Project**: a Wikimedia wiki code as used by the pageviews data, e.g. `en.wikipedia`.
  Configured in `ingest.projects`.
- **Daily_Dump**: the file `pageview_complete/YYYY/YYYY-MM/pageviews-YYYYMMDD-user.bz2`.
- **Dump_Connector**: the component that downloads, verifies and extracts a Daily_Dump.
- **Pageviews_API_Connector**: the component calling the per-article pageviews endpoint.
- **Top_API_Connector**: the component calling the daily `top` endpoint.
- **Metadata_Connector**: the component calling the MediaWiki Action API (title resolution,
  redirects, namespaces).
- **Wikidata_Connector**: the component calling `wbgetentities` and WDQS.
- **Seeding_Command**: `wikitrends ingest seed`, which builds the tracked-topic candidate list.
- **Bronze_Writer**: the component writing Bronze_Batches and dump extracts to the working lake.
- **Bronze_Batch**: one NDJSON.gz file holding up to `ingest.batch_max_records` request records.
- **Logical_Key**: the stable identity of one unit of source data, e.g.
  `pageviews_api|en.wikipedia|user|Meta_Platforms|20150701|20261223` or
  `top_api|en.wikipedia|all-access|2025-01-01`.
- **Request_Log**: append-only ops table `ops/request_log/` with one row per HTTP attempt.
- **Gap_Ledger**: append-only ops table `ops/gap_events/` of gap events; the current gap state is
  derived by folding the events.
- **Ingest_Validator**: the checks in Requirement 14 that run before bronze data is accepted.
- **Target_Date**: a UTC calendar day the daily run must ingest.
- **Latest_Available_Date**: the newest UTC day for which the Daily_Dump is published.
- **Tracked_Title_Set**: the titles (primary, redirects, former titles) of all tracked topics in a
  Project, as known from the latest metadata in bronze.
- **Checkpoint**: a snapshot published by `SnapshotStore.publish` during or at the end of a run.
- **Reconciliation_Study**: the experiment in Requirement 9 and its committed script and report.
- **Source_Decision**: the recorded outcome of Requirement 10, stored in
  `config/source_decision.yaml`.

## Requirements

### Requirement 1: Compliant Wikimedia HTTP access

**User Story:** As the maintainer, I want every Wikimedia request to follow the access policy, so
that the project is never blocked and never overloads Wikimedia.

#### Acceptance Criteria

1. THE Wikimedia_Client SHALL send `User-Agent: WikiTrends/<version> (<contact>) httpx/<version>` on every request, where `<contact>` is the configured contact.
2. THE Wikimedia_Client SHALL send at most one request at a time per Rate_Group and pace requests so that no 60-second window contains more than the configured `http.requests_per_minute` (default 60) requests per Rate_Group.
3. WHEN a response has status 429 or 503, THE Wikimedia_Client SHALL hold all further requests in that Rate_Group for the `Retry-After` duration (or at least 5 s when absent), halve the Rate_Group's rate, and restore it linearly over 10 minutes.
4. THE Wikimedia_Client SHALL apply one shared limiter to all hosts in the `wikimedia_api` Rate_Group and a separate limiter with at most 2 concurrent connections to the `wikimedia_dumps` Rate_Group.
5. IF a run's request budget is exhausted, THEN THE Wikimedia_Client SHALL stop sending requests and THE Ingestion_Pipeline SHALL publish a Checkpoint and exit with code 0 and status `budget_exhausted`.
6. THE Wikimedia_Client SHALL cache successful responses for Logical_Keys whose date range ends before the current UTC day minus 2 days, and SHALL NOT re-request a cached key.
7. IF the configured contact is missing, THEN THE Wikimedia_Client SHALL refuse to start and report the configuration exit code.
8. THE Wikimedia_Client SHALL provide a streaming download that writes to a temporary file, resumes an interrupted transfer with an HTTP `Range` request, and verifies that the received byte count equals `Content-Length`.

### Requirement 2: Request log and provenance

**User Story:** As an operator, I want a record of every request and of where every bronze byte
came from, so that I can audit, resume and debug ingestion.

#### Acceptance Criteria

1. THE Wikimedia_Client SHALL append one Request_Log row per HTTP attempt containing run_id, Rate_Group, source, Logical_Key, url_hash (SHA-256 of URL), HTTP status, attempt number, bytes received, latency in milliseconds, outcome and error class.
2. THE Bronze_Writer SHALL record for each stored Logical_Key the bronze object key and line number that holds it.
3. THE Bronze_Writer SHALL store, with every dump extract, a provenance record containing the source URL, byte size, `Last-Modified`, SHA-256 of the downloaded file, parser version and run_id.
4. WHEN a run ends, THE Ingestion_Pipeline SHALL write the Request_Log rows of that run to `ops/request_log/run=<run_id>.parquet` before the final Checkpoint.

### Requirement 3: Per-article pageviews connector

**User Story:** As the pipeline, I want the full daily history of a title, so that topics can be
backfilled without downloading years of dumps.

#### Acceptance Criteria

1. THE Pageviews_API_Connector SHALL request `per-article/{project}/all-access/{agent}/{title}/daily/{start}/{end}` with `agent` from configuration (default `user`) and the title percent-encoded so that `/`, `?`, `%`, `#` and non-ASCII characters round-trip.
2. WHEN the response status is 200, THE Pageviews_API_Connector SHALL validate the payload against the per-article contract and pass the raw body with request metadata to the Bronze_Writer.
3. WHEN the response status is 404, THE Pageviews_API_Connector SHALL record outcome `no_data` for the Logical_Key and SHALL NOT write any zero values.
4. THE Pageviews_API_Connector SHALL support a full-history mode (2015-07-01 to the last complete UTC day) and a date-range mode.
5. IF a 200 payload contains an item whose project, article, agent, granularity or timestamp does not match the request, THEN THE Pageviews_API_Connector SHALL reject the payload, store it under `bronze/rejected/`, and record outcome `contract_violation`.

### Requirement 4: Top-articles connector and gap ledger

**User Story:** As the pipeline, I want daily top lists for every available date with every gap
tracked, so that historical leaderboards are as complete as the source allows and gaps are
disclosed.

#### Acceptance Criteria

1. THE Top_API_Connector SHALL request `top/{project}/all-access/{yyyy}/{mm}/{dd}` for each requested date from 2015-07-01.
2. WHEN a date returns 404, THE Top_API_Connector SHALL append a `gap_opened` or `gap_attempt` event to the Gap_Ledger with dataset, project, date, attempt number and `next_retry_at`, using retry delays of 1 h, 6 h, 24 h, 3 d and 7 d.
3. WHEN a previously missing date returns 200, THE Top_API_Connector SHALL store the data and append a `gap_closed` event.
4. WHEN a gap has 5 failed attempts, THE Gap_Ledger SHALL derive the state `persistent` for it and list it in the run summary as a candidate for dump-based repair.
5. THE Top_API_Connector SHALL NOT cache 404 responses, because Phase 0 observed 404s that later returned 200.

### Requirement 5: Daily dump download and integrity

**User Story:** As the pipeline, I want each Daily_Dump downloaded completely and verified, so
that a corrupted or partial file never produces data.

#### Acceptance Criteria

1. THE Dump_Connector SHALL download the Daily_Dump through the Wikimedia_Client streaming download into a temporary directory and SHALL delete the compressed file after the extract is written or the attempt fails.
2. WHEN the Daily_Dump for a date returns 404, THE Dump_Connector SHALL report `not_available` for that date without failing the run.
3. THE Dump_Connector SHALL decompress the file as multi-stream bzip2 and SHALL fail the date with `corrupt_file` IF decompression reports a CRC error or the final stream does not reach end-of-stream.
4. IF the received byte count differs from `Content-Length` after 3 resumed attempts, THEN THE Dump_Connector SHALL fail the date with `incomplete_download`.
5. WHERE Wikimedia publishes a checksum file for the dump directory, THE Dump_Connector SHALL verify the downloaded file against it and fail the date with `checksum_mismatch` on difference.

### Requirement 6: Daily dump parsing and extraction

**User Story:** As the pipeline, I want each day's counts for tracked titles and the most viewed
articles extracted from the Daily_Dump, so that daily ingestion cost does not grow with the
number of tracked topics.

#### Acceptance Criteria

1. THE Dump_Connector SHALL parse rows of the form `wiki_code title page_id access_method daily_total hourly_counts` and SHALL accept rows with and without the `page_id` column.
2. THE Dump_Connector SHALL decode `hourly_counts` (hour letters `A`=00 to `X`=23 UTC) and SHALL count rows whose hourly values do not sum to `daily_total`.
3. THE Dump_Connector SHALL keep only rows whose wiki code is in `ingest.projects` and whose bytes decode as UTF-8, and SHALL count rows dropped for invalid UTF-8.
4. THE Dump_Connector SHALL write for each Project and date one Parquet extract containing every row whose title is in the Tracked_Title_Set or among all listed redirects of tracked topics, and every row of the top `ingest.dump_top_n` (default 5,000) main-namespace titles ranked by views summed over access methods.
5. THE extract SHALL keep each access method (`desktop`, `mobile-web`, `mobile-app`) as a separate row with the raw title, `page_id` (nullable), `daily_total` and the 24 hourly counts.
6. WHEN the same Daily_Dump is extracted twice with the same parser version and inputs, THE Dump_Connector SHALL produce extracts with identical content hashes.
7. THE Dump_Connector SHALL keep the process peak resident memory at or below `ingest.max_memory_mb` (default 1,536 MB) while extracting one Daily_Dump.

### Requirement 7: Page metadata and namespaces

**User Story:** As the pipeline, I want canonical titles, redirects, page IDs, QIDs and each
wiki's namespaces, so that topics resolve correctly and non-article pages are recognized in any
language.

#### Acceptance Criteria

1. THE Metadata_Connector SHALL resolve up to 50 titles per request with `redirects=1`, `prop=pageprops|info` and `ppprop=wikibase_item`, and SHALL record normalization, redirect mappings, page IDs, QIDs and missing pages.
2. THE Metadata_Connector SHALL list the namespace-0 redirects to a page with continuation until the response contains no `continue` element.
3. THE Metadata_Connector SHALL fetch each Project's namespaces and namespace aliases (`meta=siteinfo&siprop=namespaces|namespacealiases`) at most once per run and SHALL use them to classify titles as main-namespace or not.
4. THE Ingestion_Pipeline SHALL normalize titles to a `title_key` (NFC, spaces to underscores, first character upper-cased where the Project's case setting is `first-letter`), and normalizing a `title_key` again SHALL return it unchanged.

### Requirement 8: Wikidata metadata and topic seeding

**User Story:** As the maintainer, I want the initial topic universe built from Wikidata and
configuration, so that categories contain notable topics and every inclusion is explained.

#### Acceptance Criteria

1. THE Wikidata_Connector SHALL fetch entities in batches of at most 50 with English labels and descriptions, claims P31, P279, P577, P570 and P571, and sitelinks for the configured Projects.
2. THE Seeding_Command SHALL run one WDQS query per category class mapping in `config/categories.yaml`, ordered by sitelink count and capped per category, sending at most one WDQS query per 5 seconds with a 60-second timeout.
3. THE Seeding_Command SHALL merge Wikidata seeds, discovery candidates (QID-bearing main-namespace titles from the last 90 days of top lists) and the additions and removals in `config/topics/*.yaml` into one candidate list in bronze, recording the inclusion reason for every topic.
4. After extraction THE Seeding_Command SHALL select material redirects as those whose views in the most recent 7 available Daily_Dump extracts are at least `ingest.redirect_share_min` (default 1 %) of the topic's total views over the same days.

### Requirement 9: Dump vs API reconciliation study

**User Story:** As the maintainer, I want measured evidence that dumps and the per-article API
report the same numbers, so that switching the daily source does not silently change statistics.

#### Acceptance Criteria

1. THE Reconciliation_Study SHALL use a sample of at least 100 en.wikipedia titles stratified into high (≥ 10,000 daily views), medium (100–9,999), low (1–99), renamed or redirect pairs, and non-ASCII titles, plus at least 10 ja.wikipedia titles, selected by a seeded, committed procedure.
2. THE Reconciliation_Study SHALL cover at least 14 UTC dates including 7 consecutive recent days, a month boundary, a daylight-saving change date in the US and in the EU, a date in April 2020 (automated-agent introduction) and 2021-10-27 to 2021-10-29 (Facebook, Inc. rename).
3. THE Reconciliation_Study SHALL compare dump values with per-article API values for agent `user` at daily granularity per access method and summed, and at hourly granularity for at least 5 titles on 2 dates.
4. THE Reconciliation_Study SHALL report per stratum: share of exact matches, median and 99th-percentile relative difference `|dump − api| / max(api, 1)`, and aggregate bias `Σ dump / Σ api − 1`.
5. THE Reconciliation_Study SHALL determine and document: whether a redirect view is counted under the redirect title only, the target only, or both; whether `page_id` stays constant through a rename; whether zero-view days are omitted by the API; and whether dump rows for one page appear under multiple title spellings.
6. THE Reconciliation_Study SHALL write its results only from measured data to `docs/benchmarks/dump-api-reconciliation.md` and commit the script, sample definition and raw comparison table so that it can be re-run.

### Requirement 10: Source selection decision

**User Story:** As the maintainer, I want a pre-registered rule for choosing the daily source, so
that the choice follows evidence and cannot be tuned after seeing the results.

#### Acceptance Criteria

1. THE project SHALL adopt the Daily_Dump as the primary daily source for tracked titles only IF, for pairs with API views ≥ 10, exact matches are ≥ 99.0 %, the 99th-percentile relative difference is ≤ 1.0 %, the aggregate bias is within ±0.1 % overall and within ±0.5 % in every stratum, and the redirect counting behavior is determined.
2. IF any criterion in 10.1 fails, THEN THE project SHALL use the per-article API as the primary daily source for tracked titles and the Daily_Dump only for Wikipedia-wide top-N leaderboards, disclosed in METHODOLOGY.md.
3. THE Ingestion_Pipeline SHALL read the primary daily source from the Source_Decision, which records the decision, the date, the study commit and the measured values.
4. WHILE the Source_Decision does not exist, THE Ingestion_Pipeline SHALL use the per-article API for tracked titles and record `source=api`.
5. THE Ingestion_Pipeline SHALL compare a rotating sample of 20 tracked titles per day against the non-primary source and record disagreements in `ops/dq_results`.

### Requirement 11: Bronze layout, idempotency and contracts

**User Story:** As a data engineer, I want bronze data stored in a stable, versioned layout with
one copy per Logical_Key, so that reprocessing is reproducible and snapshots stay within GitHub
limits.

#### Acceptance Criteria

1. THE Bronze_Writer SHALL write API request records in Bronze_Batches of at most `ingest.batch_max_records` (default 500) records, under `bronze/<source>/project=<project>/batch=<run_id>-<seq>.ndjson.gz`.
2. THE Bronze_Writer SHALL write dump extracts to `bronze/dump_daily/project=<project>/date=<YYYY-MM-DD>/extract.parquet` with `_source.json` beside it, replacing an existing extract for the same date atomically.
3. WHEN a Logical_Key already has a stored record, THE Ingestion_Pipeline SHALL skip it unless `--refresh` is given.
4. EVERY bronze record SHALL carry `schema_version`, and THE project SHALL keep a Pydantic contract and a schema fingerprint test for every bronze dataset so that an unplanned change to any contract fails CI.
5. WHEN an upstream payload contains fields not in its contract, THE Ingestion_Pipeline SHALL store the payload unchanged, count the unknown field names in the run metrics and log a warning.
6. THE Ingestion_Pipeline SHALL create at most 200 new lake files per run, so that a Checkpoint stays below the 1,000-asset limit of a GitHub release.
7. THE Bronze_Writer SHALL maintain `bronze/_index/<source>/project=<project>.parquet` mapping every stored Logical_Key to its bronze object key, line number, outcome and run_id, rewritten atomically at the end of each run.

### Requirement 12: Backfill orchestration and checkpointing

**User Story:** As an operator, I want backfills that can be interrupted and resumed at any point,
so that a multi-hour backfill never loses or duplicates work.

#### Acceptance Criteria

1. THE command `wikitrends backfill --source {per_article|top|metadata} [--from DATE] [--to DATE] [--topics FILE] [--project P]` SHALL process work in chunks of at most `ingest.batch_max_records` Logical_Keys.
2. THE Ingestion_Pipeline SHALL publish a Checkpoint at least every `ingest.checkpoint_minutes` (default 30) and before stopping at `ingest.max_runtime_minutes` (default 300).
3. WHEN a backfill is restarted after an interruption at any point, THE Ingestion_Pipeline SHALL end with the same set of stored Logical_Keys as an uninterrupted run and no Logical_Key stored twice.
4. WHEN a backfill finishes, THE Ingestion_Pipeline SHALL print a summary with keys requested, stored, `no_data`, failed, remaining, open gaps and persistent gaps.

### Requirement 13: Daily incremental ingestion

**User Story:** As an operator, I want one daily command that catches up on every missing day,
so that outages and late source files recover without manual work.

#### Acceptance Criteria

1. WHEN `wikitrends ingest daily` runs, THE Ingestion_Pipeline SHALL compute the Target_Dates as every date without primary success from the first recorded day through Latest_Available_Date, oldest first (only the latest date on first run), capped at `ingest.max_catchup_days` (default 14).
2. THE Ingestion_Pipeline SHALL determine the Latest_Available_Date by HEAD requests to Daily_Dump URLs, starting at yesterday (UTC) and stepping back at most 3 days.
3. WHEN the primary source for a Target_Date is not available and the run is started with `--final-attempt`, THE Ingestion_Pipeline SHALL ingest tracked titles from the other source and mark the date `source=fallback`.
4. WHEN a date previously ingested as `fallback` later becomes available from the primary source, THE Ingestion_Pipeline SHALL ingest it from the primary source and record the reconciliation in `ops/dq_results`.
5. THE Ingestion_Pipeline SHALL refresh metadata for at most 500 titles per run that entered the daily top-N for the first time, and retry at most 50 due Gap_Ledger entries per run.
6. THE Ingestion_Pipeline SHALL write a run summary listing each Target_Date with its source and status (`ingested`, `not_available`, `failed`, `fallback`).

### Requirement 14: Ingestion data quality

**User Story:** As a maintainer, I want structural errors in source data caught at ingestion, so
that data errors are never mistaken for popularity spikes and never reach silver.

#### Acceptance Criteria

1. IF malformed dump lines, rows with invalid UTF-8, or rows whose hourly values do not sum to `daily_total` exceed 0.1 % of a Project's rows for a date, THEN THE Ingest_Validator SHALL fail that date.
2. IF a Project's dump row count or total views for a date deviates by more than `ingest.volume_tolerance` (default 30 %) from the median of the previous 7 ingested dates (skip with fewer than 7), THEN THE Ingest_Validator SHALL fail that date unless it is listed in `config/known_anomalies.yaml`.
3. THE Ingest_Validator SHALL compare a Project's dump total of `user` views with the aggregate API value for the same date and warn above 1 % difference until the study confirms comparability, then fail above 1 %.
4. IF a top-list payload has more than 1,000 articles, ranks that are not non-decreasing, views that increase with rank, or duplicate titles, THEN THE Ingest_Validator SHALL reject the payload as a `contract_violation`.
5. THE Ingest_Validator SHALL reject negative or non-integer view counts, dates outside [2015-07-01, current UTC day − 1] and dates that differ from the requested date.
6. THE Ingest_Validator SHALL NOT remove or alter rows because of high views for a single title; it SHALL only flag titles whose views exceed `ingest.single_title_share_flag` (default 5 %) of the Project total for review by Spec 04.
7. WHEN a date fails validation, THE Ingestion_Pipeline SHALL keep the previously accepted data for that date, store the rejected extract under `bronze/rejected/`, and record the failure in `ops/dq_results`.

### Requirement 15: Ops tables, compaction and storage budget

**User Story:** As the maintainer, I want ops history kept compact, so that snapshots and restores
stay fast for years under the $0 budget.

#### Acceptance Criteria

1. THE Ingestion_Pipeline SHALL write `ops/request_log`, `ops/gap_events` and `ops/dq_results` as one Parquet file per run, and SHALL NOT rewrite rows of a previous run except during compaction.
2. WHEN a calendar month has ended, THE command `wikitrends ops compact` SHALL merge that month's per-run files of each ops table (including `ops/runs`) and that month's Bronze_Batches of each source and Project into `month=<YYYY-MM>` files with identical record content, update `bronze/_index/`, and delete the merged files.
3. THE Ingestion_Pipeline SHALL delete dump extracts older than `ingest.bronze_dump_retention_days` (default 30) from the working lake before the final Checkpoint.
4. THE Ingestion_Pipeline SHALL record per run the counters `http_requests`, `http_bytes_downloaded`, `dump_bytes_downloaded`, `bronze_files_written`, `bronze_bytes_written`, `rows_extracted` and `keys_stored`.

### Requirement 16: Ingestion workflows

**User Story:** As the maintainer, I want ingestion to run in GitHub Actions without a server, so
that data collection is automated at $0.

#### Acceptance Criteria

1. THE repository SHALL contain `.github/workflows/backfill.yml` (manual dispatch with source, date range, Project and topic-file inputs) and `.github/workflows/ingest-daily.yml` (manual dispatch only. Leave 03:40, 06:40, 10:40 and 16:40 UTC schedule lines commented until D-S1 through D-S3 are resolved).
2. BOTH workflows SHALL use one concurrency group `lake-writer` with `cancel-in-progress: false`, grant `contents: write` only to the job that publishes snapshots, and set `timeout-minutes` below the 6-hour job limit.
3. WHEN a workflow run stores new data, THE workflow SHALL publish a Checkpoint and upload the run summary as the job summary.
4. WHEN a workflow run finds no Target_Date to ingest, THE workflow SHALL exit without publishing a Checkpoint and SHALL report its run metrics in the job summary only.
5. On a per-date validation failure, preserve prior accepted data, retain rejected files and DQ records, continue, publish safe results and exit 4. On storage, configuration or unexpected failure, publish nothing. IF the ingestion command fails, THEN THE workflow SHALL NOT publish a Checkpoint containing that run's unvalidated bronze data and SHALL fail the job.

### Requirement 17: Partial restore and carry-forward publication

**User Story:** As the maintainer, I want runs to download only the lake prefixes they need
without the next snapshot losing the files they did not download, so that runs stay fast and no
data silently disappears.

#### Acceptance Criteria

1. THE SnapshotStore SHALL support publishing with carry-forward, in which every parent manifest entry whose path is absent from the local lake is copied unchanged into the new manifest.
2. WHILE publishing with carry-forward, THE SnapshotStore SHALL remove a parent entry only IF its path is listed in the explicit deletion set passed to publish.
3. WHEN a publish with carry-forward completes, THE new manifest SHALL contain every parent path except the deleted ones, and every carried entry SHALL keep its original `sha256` and `stored_in`.
4. THE ingestion workflows SHALL restore only `bronze/_index/`, `ops/` and dump extracts of the last `ingest.bronze_dump_retention_days` days, and SHALL publish with carry-forward.
5. THE Ingestion_Pipeline SHALL keep the number of files under `bronze/` and `ops/` at or below 400 after compaction, so that a full restore stays within the GitHub API request limits of one workflow run.
