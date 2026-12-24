# Spec 02 — Wikimedia Ingestion: Requirements

## Introduction

Collect pageview data and topic metadata from Wikimedia into the bronze layer, compliantly,
resumably and idempotently. Source behavior this spec relies on is recorded in `DATA_SOURCES.md`;
items marked [Hypothesis] there are verified by task 1 before dependent code is written.

Dependencies: Spec 01. Blocks: Specs 03, 04.

## Requirement 1 — Compliant HTTP client

**User story:** As the maintainer, I want every Wikimedia request to follow the access policy, so
that the project is never blocked.

1. THE client SHALL send `User-Agent: WikiTrends/<version> (<contact>) httpx/<version>` on every request.
2. THE client SHALL enforce a per-host token bucket at the configured rate (default 60/min) and
   concurrency 1.
3. WHEN a response is 429 or 503 with `Retry-After` THE client SHALL wait that long before any
   further request to that host, and SHALL halve the session rate for 10 minutes.
4. WHEN a response is 429/503 without `Retry-After`, or a timeout/connection error occurs, THE client
   SHALL retry with exponential backoff (base 5 s, factor 2, full jitter, cap 5 min) up to the
   configured maximum attempts.
5. WHEN a 4xx other than 404/429 occurs THE client SHALL NOT retry and SHALL record the failure.
6. THE client SHALL accept plain-text error bodies (observed for 429) without raising parse errors.
7. THE client SHALL enforce a per-run request budget; IF the budget is exhausted THEN the run SHALL
   stop requesting, persist progress, and exit successfully with a "budget exhausted" status.
8. THE client SHALL cache successful responses for immutable keys (date ranges fully in the past)
   on disk and SHALL NOT re-request a cached key.

## Requirement 2 — Request ledger

**User story:** As an operator, I want a record of every request, so that I can resume, audit and
debug ingestion.

1. THE system SHALL record per request: run_id, source, logical key, URL hash, status, attempts,
   bytes, latency, bronze object key, error class.
2. WHEN a run restarts THE system SHALL skip logical keys already stored successfully in bronze.

## Requirement 3 — Per-article pageviews connector

**User story:** As the pipeline, I want full daily history for a title, so that topics can be
backfilled.

1. THE connector SHALL request `per-article/{project}/all-access/user/{title}/daily/{start}/{end}`
   with titles percent-encoded safely (slashes, `?`, `%`, unicode).
2. WHEN the response is 200 THE connector SHALL store the raw body plus request metadata in bronze.
3. WHEN the response is 404 THE connector SHALL record `no_data` and SHALL NOT write any zeros.
4. THE connector SHALL support a full-history mode (2015-07-01 → yesterday) and a range mode.

## Requirement 4 — Top-articles connector and gap ledger

**User story:** As the pipeline, I want daily top lists for every available date, with known gaps
tracked, so that historical leaderboards are as complete as the source allows.

1. THE connector SHALL request `top/{project}/all-access/{yyyy}/{mm}/{dd}` per date.
2. WHEN a date returns 404 THE system SHALL add or update a gap-ledger entry
   (dataset, date, attempts, first_seen, next_retry_at) with retry delays of 1 h, 6 h, 24 h, 3 d, 7 d.
3. WHEN a gap later succeeds THE system SHALL close the entry and store the data.
4. AFTER 5 failed attempts THE entry SHALL be marked `persistent` and listed for dump-based repair.

## Requirement 5 — Daily dump connector

**User story:** As the pipeline, I want each day's complete pageview counts from the daily dump, so
that daily ingestion cost does not grow with the number of topics.

1. THE connector SHALL stream `pageviews-YYYYMMDD-user.bz2` (download → bz2 decompress → line filter)
   without writing the decompressed file to disk.
2. THE parser SHALL accept both 6-column and 5-column (no page_id) rows and SHALL count and log
   malformed lines; IF malformed lines exceed 0.1 % THEN the day SHALL fail validation.
3. THE connector SHALL keep only rows for the configured project(s) and aggregate access methods
   per (title, page_id) while also keeping desktop/mobile-web/mobile-app components.
4. THE connector SHALL write to bronze: rows for tracked title sets, and the top N (default 5,000)
   main-namespace rows by total views; plus `_source.json` with URL, byte size, SHA-1, HTTP
   `Last-Modified`.
5. WHEN the file for a date is not yet published THE connector SHALL report `not_available` without error.
6. THE connector SHALL use at most 2 concurrent connections to dumps.wikimedia.org.

## Requirement 6 — Page metadata connector (Action API)

**User story:** As the pipeline, I want canonical titles, redirect targets, page IDs and QIDs, so
that topics are resolved correctly.

1. THE connector SHALL query up to 50 titles per request with `redirects=1`,
   `prop=pageprops|info`, `ppprop=wikibase_item`.
2. THE connector SHALL record normalization, redirect mappings and `missing` pages.
3. THE connector SHALL list redirects to a page (`prop=redirects`, namespace 0) with continuation.

## Requirement 7 — Wikidata connector and topic seeding

**User story:** As the maintainer, I want an initial topic universe built from Wikidata and config,
so that categories are populated with notable topics.

1. THE connector SHALL fetch entities in batches of 50 (`wbgetentities`) with labels, descriptions,
   claims P31/P279/P577/P570/P571 and sitelinks for configured languages.
2. THE seeding command SHALL run one WDQS query per category class mapping (from
   `config/categories.yaml`), ordered by sitelink count, capped per category.
3. THE seeding SHALL merge Wikidata seeds, discovery candidates (QID-bearing articles from recent
   top lists) and `config/topics/*.yaml` additions/removals into one candidate list in bronze, with
   the reason each topic was included.
4. WDQS queries SHALL be sent at most 1 per 5 seconds and SHALL time out at 60 s.

## Requirement 8 — Orchestration commands

**User story:** As an operator, I want backfill and daily commands that can be interrupted and
re-run safely, so that I never corrupt data or double-count.

1. `wikitrends backfill --source {per_article|top|metadata} --from --to [--topics]` SHALL process
   work in chunks and stop cleanly before a configured wall-clock limit (default 5 h).
2. `wikitrends ingest daily` SHALL determine all missing dates up to the latest available source
   date and ingest each, preferring the dump; IF the dump is unavailable at the final daily slot THEN
   it SHALL fetch tracked titles via the per-article API marked `api_fallback`.
3. Re-running either command for the same inputs SHALL NOT create duplicate bronze objects for the
   same logical key.

## Requirement 9 — Dump vs API consistency study (owner requirement A)

**User story:** As the maintainer, I want evidence that the daily dumps and the per-article API
report the same numbers, so that switching the daily source does not silently change statistics.

1. BEFORE the daily dump becomes the primary daily source, THE project SHALL run a reconciliation
   study comparing dump-derived and API values for a stratified sample of at least 100 articles
   (high, medium and low traffic; renamed; redirect targets; non-ASCII titles) over at least 14
   dates, including a month boundary and a DST-change date.
2. THE study SHALL verify, and document the result for each: agent classification (`user` file
   vs API `agent=user`), access-method aggregation (desktop + mobile-web + mobile-app vs
   `all-access`), day boundaries (UTC), handling of zero-view days, redirect titles, and page IDs
   across renames.
3. THE study SHALL report per-article and aggregate differences (absolute, relative, share of
   exact matches) in `docs/benchmarks/dump-api-reconciliation.md`, with the script and inputs
   committed so it can be re-run.
4. IF any systematic difference is found THEN the spec SHALL document the reconciliation strategy
   (e.g. which source wins, correction rules) before the switch, and METHODOLOGY.md SHALL disclose it.
5. AFTER the switch, THE daily pipeline SHALL re-check a small rotating sample against the API and
   record disagreements in the data-quality results.

## Testing requirements

- Unit: limiter timing (fake clock), backoff schedule, `Retry-After` parsing (seconds and HTTP-date),
  title encoding, dump line parser (both shapes, malformed, unicode), gap-ledger schedule.
- Integration: recorded fixtures for 200, 404, 429-with-plain-text, 503; resume after simulated crash.
- Opt-in live smoke tests (`-m live`): one request per endpoint.

## Completion criteria

- Hypothesis checks in task 1 resolved and DATA_SOURCES.md updated.
- Reconciliation study (Requirement 9) completed and accepted by the owner.
- Backfill of the seeded topic universe and full top-list history completed on real data.
- Daily ingest succeeded for 5 consecutive days in CI, including at least one catch-up.
- No 429 responses during a normal daily run.
