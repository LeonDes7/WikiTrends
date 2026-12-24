# Spec 02 — Wikimedia Ingestion: Design

## Module map

```
wikitrends/http/
  client.py      # WikimediaClient: get(url, key, immutable) -> Response | NoData
  limiter.py     # per-host token bucket, global slowdown state, injectable clock
  retry.py       # policy table: status -> action; backoff with full jitter
  cache.py       # content-addressed on-disk cache for immutable keys
wikitrends/sources/
  pageviews_api.py   # per-article
  top_api.py         # top + gap ledger integration
  dumps.py           # streaming daily (and later monthly) dump reader
  mediawiki.py       # Action API: resolve titles, list redirects
  wikidata.py        # wbgetentities, WDQS seeding
wikitrends/ops/
  request_log.py  gap_ledger.py  runs.py
wikitrends/ingest/
  backfill.py  daily.py  seeding.py
```

## Retry policy

| Condition | Action |
|---|---|
| 200 | Store |
| 404 (per-article) | Record `no_data`; no retry |
| 404 (top) | Gap ledger entry; no immediate retry |
| 429 / 503 with Retry-After | Sleep Retry-After (+ jitter ≤ 1 s); halve rate for 10 min; retry |
| 429 / 503 without, 5xx, timeout, connect error | Exponential backoff 5 s × 2ⁿ, full jitter, cap 300 s; max 6 attempts |
| Other 4xx | Fail key; no retry |

The halved rate recovers linearly to the configured rate. Rationale: in Phase 0 a 429 was followed
by minutes of further 429s at only ~20 req/min, so backing off one request is not enough.

## Bronze record shape (API sources)

One NDJSON line per request:

```json
{"source":"pageviews_api","key":"en.wikipedia|Meta_Platforms|20150701|20261223",
 "url":"https://wikimedia.org/api/rest_v1/...","status":200,
 "requested_at":"2026-12-24T07:00:01Z","latency_ms":182,"attempts":1,
 "run_id":"20261224T0700Z-a1b2","body":{...raw JSON...}}
```

`body` is kept verbatim so silver can be rebuilt if parsing logic changes.

## Dump streaming

```
httpx.stream(GET url) --> bz2.BZ2Decompressor (incremental) --> line splitter
  --> fast prefix check b"en.wikipedia " --> parse --> accumulate in DuckDB appender / Arrow batches
```

- Memory bound: chunks of 1 MiB; only the target project's rows are materialized.
- Throughput measured in Phase 0: ~12.8 MB/s compressed on one core; a ~500 MB file ≈ 40 s of CPU.
  If CPU becomes a bottleneck, pipe through `lbzip2 -dc` (available via apt on the runner).
- Top-N selection: sum views per (title, page_id) across access methods, exclude non-main
  namespaces by prefix list from `config/exclusions.yaml`, keep top N.
- Integrity: record `Content-Length`, compute SHA-1 while streaming, compare with the dumps
  `sha1sums` file if one is published for this directory (verify in task 1).

## Hypotheses to verify first (task 1)

| Hypothesis | Test |
|---|---|
| Per-article API omits zero-view days | Request a very low-traffic article for a year; compare with dump rows |
| Dump `-user` contains only `user` agent | Inspect a full daily file's agent semantics vs API `agent=user` totals |
| Redirect traffic is recorded under the redirect title/page_id | Compare `Facebook,_Inc.` dump rows vs API |
| page_id persists across renames | Compare `Meta_Platforms` page_id in Action API with dump rows before 2021-10-28 under `Facebook,_Inc.` (requires one monthly or daily file from Oct 2021) |
| Dump and API agree | Sum 20 sampled titles for one day from both |

Each outcome is written to DATA_SOURCES.md. If page_id is rename-proof, Spec 03 uses page_id as the
primary series key for dump-derived data.

## Topic seeding

`config/categories.yaml` maps categories to Wikidata classes, e.g.:

```yaml
- id: video-games
  name: Video Games
  classes: [Q7889]            # video game
  cap: 250
- id: programming-languages
  name: Programming Languages
  classes: [Q9143]
  cap: 120
```

WDQS query template: items with `wdt:P31/wdt:P279*` in classes, an enwiki sitelink, ordered by
`wikibase:sitelinks` desc, `LIMIT cap`. Class mappings for all 14 categories are drafted in task 7
and reviewed by the owner; "Public Figures" uses Q5 with occupation filters to keep it bounded.

## Daily run sequence

1. `targets = dates in (last_published, latest_available]` where `latest_available` is probed via
   a HEAD request to the dump URL, then the per-article API for a canary title.
2. For each target date: dump connector → bronze; on `not_available` at the final slot →
   api_fallback for tracked titles.
3. Metadata refresh for titles first seen in the last run's top-N (bounded, e.g. ≤ 500 titles).
4. Gap-ledger retries due now (bounded, e.g. ≤ 50 requests).
5. Emit run summary to `ops/runs`.

## Testing

- Fake clock + fake transport for limiter/retry tests; no sleeping in unit tests.
- `respx` recorded fixtures (real responses captured once by a script, committed under
  `pipeline/tests/fixtures/http/`, labelled as captured with date).
- Synthetic small `.bz2` dump fixtures built in tests (both row shapes, unicode, malformed lines).
- Crash-resume test: kill after N requests, restart, assert no duplicate bronze keys and no lost keys.
