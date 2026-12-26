# Data Sources

V2 uses daily top lists for discovery and browser requests for article lookup.
See [weekly coverage](METHODOLOGY.md#coverage-and-publication) for current rules.

Historical evidence: Phase 0 verification, performed 2026-12-24 (UTC) from a residential connection.
Every claim below is tagged:

- **[Verified]** observed directly by a live request or read from official documentation on 2026-12-24.
- **[Documented]** stated in official documentation but not exercised by us.
- **[Hypothesis]** plausible, must be verified in Phase 1 before code depends on it.

Raw evidence lives in `research/` (scripts and CSV output).

**v1 usage:** per-article API for tracked topics, Action API and Wikidata for metadata. Daily dumps are
disabled for v1 (see `ARCHITECTURE.md` section 3); their facts below are kept for later use.

## 1. Wikimedia Analytics API (AQS) — pageviews

Base: `https://wikimedia.org/api/rest_v1/metrics/pageviews/`
Docs: https://doc.wikimedia.org/generated-data-platform/aqs/analytics-api/reference/page-views.html

### 1.1 Licensing and access policy

| Fact | Status |
|---|---|
| Data is CC0 1.0 | [Verified] access-policy page |
| A `User-Agent` header is required; clients without one "may be blocked without notice" | [Verified] access-policy page |
| Preferred UA format: `<client>/<version> (<contact>) <library>/<version>` | [Verified] |
| Browser JS should send `Api-User-Agent` instead | [Verified] |
| "Wait for each request to finish before sending another" (concurrency 1) | [Verified] access-policy page |
| Bulk equivalents exist on dumps.wikimedia.org | [Verified] |

### 1.2 Rate limits (new in 2026, "subject to experimentation and change")

| Client class | Limit | Status |
|---|---|---|
| No identifying characteristics (IP only) | 10 req/min | [Verified] docs |
| Compliant User-Agent, unauthenticated | 200 req/min | [Verified] docs |
| Authenticated established editor | 2,000 req/min | [Verified] docs |
| Bot-flagged accounts, Toolforge/WMCS | Exempt (operational limits still apply) | [Verified] docs |
| Max concurrency recommended | 3 | [Verified] docs |
| 429/503 carry `Retry-After`; if absent wait ≥ 5 s or back off exponentially | [Verified] docs |

**Observed behavior [Verified]:** during the Phase 0 coverage scan (sequential, ~130 req/min, plus
a few manual probes) we received HTTP 429 with `x-envoy-ratelimited: true` and `Retry-After: 3`
and `Retry-After: 15`. The body was plain text, not JSON. After the scan stopped, requests at
roughly 20 req/min still returned 429 for several minutes before recovering after a ~3-minute pause.

**Conclusion:** the documented 200 req/min is a ceiling, not a safe operating point. The client must
default to a much lower rate (60 req/min proposed), concurrency 1, and treat 429 as a signal to slow
the whole session down, not only the failing request.

### 1.3 Per-article endpoint

`/per-article/{project}/{access}/{agent}/{article}/{granularity}/{start}/{end}`

| Fact | Status |
|---|---|
| Example request from the brief returns 200 with 7 daily items | [Verified] |
| A single request can return the full history (2015-07-01 → yesterday). Albert Einstein: 4,194 rows, 641,531 bytes, 452 ms | [Verified] |
| End date may be in the future; the response is truncated to available data | [Verified] |
| Data for day D was available by 06:48 UTC on D+1 for most titles | [Verified] once |
| Latest day can be missing for some titles at the same moment (`Meta_Platforms` ended at 2026-12-22 while others ended 2026-12-23) | [Verified] |
| `Python_(programming_language)` works with literal or `%28 %29` encoded parentheses | [Verified] |
| Titles with commas (`Facebook,_Inc.`) work unencoded | [Verified] |
| Nonexistent article → HTTP 404 with JSON problem body. **The same 404 body is used for "no data"**, so 404 cannot distinguish "article missing" from "no views in range" | [Verified] |
| `agent=automated` is available per article | [Verified] |
| Successful responses: `cache-control: s-maxage=14400, max-age=14400`. 404 responses: `s-maxage=600` | [Verified] |
| Days with zero views are omitted from the response (so a gap may mean 0, not "unknown") | [Hypothesis] verify with a very low-traffic article |
| Granularity `monthly` is supported | [Documented] |

**Renames split history [Verified].** `Facebook,_Inc.` has continuous data from 2015-07-01; after the
rename on 2021-10-28 it keeps receiving redirect traffic (8,982 on 10-29, ~1,000/day by 11-01).
`Meta_Platforms` has data only from 2021-10-28. Any per-title series is therefore incomplete for
renamed topics. Topic-level history must sum a set of titles.

**Article creation [Verified].** `Wuthering_Waves` returns data from 2024-03-29 only. Pre-creation
days must be "not applicable", never zero.

### 1.4 Top endpoint (daily most-viewed)

`/top/{project}/{access}/{year}/{month}/{day}` (also `/{month}/all-days`)

| Fact | Status |
|---|---|
| Returns up to 1,000 articles; observed 1,000 (292 days), 999 (27 days), 998 (2 days) in the 2015-07-01 → 2016-06-10 scan | [Verified] |
| Ranks can tie (58 duplicated rank values on 2026-12-22) | [Verified] |
| Includes non-article pages: `Main_Page`, `Special:Search`, `Wikipedia:*`, `Portal:*`, `File:*`, `Help:*`, `Special:RecentChanges`, `Special:Watchlist` | [Verified] 2026-12-22 |
| Includes likely undetected automated traffic: `.xxx` (#7), `XXX:_Return_of_Xander_Cage` (#12), `XXXX_(beer)` (#13) on 2026-12-22 | [Verified] presence; automation is our inference |
| No `agent` parameter in the path | [Verified] |
| Monthly (`all-days`), per-access (`desktop`, `mobile-web`), and `top-per-country` variants respond 200 | [Verified] |
| Response ≈ 56 KB, p50 latency 84 ms | [Verified] |
| **The endpoint has gaps and flapping 404s.** See below | [Verified] |

**Coverage scan [Verified]** (`research/top_coverage_en.csv`, `research/top_404_recheck.csv`):

- 346 consecutive days scanned (2015-07-01 → 2016-06-10) before we paused because of 429s.
- 25 days (7.2 %) returned 404 on the first attempt.
- On a slow re-check (up to 3 attempts, 3 s apart), 6 recovered to 200 and 19 stayed 404.
- `2015-08-10` returned 404, then 200 twice, then 404 three times in a later re-check. The 404 is
  cached for 600 s at the edge, which likely explains some flapping.
- `2025-01-01` (the example in the brief) returned 404 on every attempt today, although the brief
  says it was tested successfully earlier.

**Conclusion:** the top endpoint cannot be the sole source of historical leaderboards. Missing days
must be tracked in a gap ledger, retried on later runs, and eventually backfilled from dumps.

### 1.5 Aggregate endpoint

`/aggregate/en.wikipedia/all-access/user/daily/...` returned ~170 M daily user views for
2026-12-20..22 [Verified]. Useful as a denominator for language-normalized metrics.

## 2. Wikimedia pageview dumps (bulk)

Dumps server policy [Verified, front page and directory listing, 2026-12-24]: the User-Agent policy is
enforced, downloads are rate-limited and capped at 3 connections per IP (WikiTrends uses at most 2).
No checksum files are published for daily `pageview_complete` files, so verify length and bzip2
integrity. Hourly `other/pageviews/` files are named by the end of the hour [Verified, Wikitech] and
are not used.

Index: https://dumps.wikimedia.org/other/pageview_complete/
Readme: https://dumps.wikimedia.org/other/pageview_complete/readme.html

| Fact | Status |
|---|---|
| CC0 | [Verified] readme |
| Daily files per agent: `pageviews-YYYYMMDD-user.bz2` (~460–660 MB) and `-automated.bz2` (~1.2–1.9 GB) for all projects | [Verified] Dec 2026 listing |
| Daily file for D usually published ~02:55–03:30 UTC on D+1; late outliers at 11:14 and 15:47 UTC | [Verified] Dec 2026 listing |
| Monthly files: `pageviews-YYYYMM-user.bz2` ≈ 3.9 GB (Nov 2026) | [Verified] |
| Monthly files can lag; 2026-06..10 were (re)published in November 2026 | [Verified] listing dates |
| Row format (daily): `wiki_code title page_id access_method daily_total hourly_counts`, space-separated, e.g. `aa.wikibooks File:… null mobile-web 2 O2` | [Verified] sample |
| Row format (monthly): same, last column is per-day counts with letter-encoded day (`S1U1`) | [Verified] sample |
| `page_id` may be `null`; "rows without page IDs have only 5 columns" (known issue) | [Verified] readme; our 2.9 M-row sample had 6 columns throughout |
| Rows are sorted by wiki code, so `en.wikipedia` sits mid-file; the whole file must be streamed | [Verified] (no `en.` rows in first 40 MiB) |
| Single-threaded Python bz2 decompressed 40 MiB → 223 MB (5.3×) in 3.27 s ≈ 12.8 MB/s compressed | [Verified] benchmark |
| Download speed from a residential line: 3.7 MB/s | [Verified] |
| A full daily user file therefore takes ≈ 2–3 min to download and ≈ 40 s to decompress on one core | Estimate from the two measurements above |
| `-user` file contains only `user` agent rows (spiders in `-automated`?) | [Hypothesis] |
| Views to a redirect are recorded under the redirect's own title and page_id | [Hypothesis] |
| `page_id` stays with the article through renames, making page_id a rename-proof key | [Hypothesis] — high value, verify first |
| Dump totals equal API totals for the same (title, day, agent) | [Hypothesis] — reconciliation test in Phase 1 |

## 3. MediaWiki Action API (en.wikipedia.org/w/api.php)

| Fact | Status |
|---|---|
| `action=query&redirects=1&prop=pageprops|info&ppprop=wikibase_item` with up to 50 titles resolves normalization, redirects, missing pages, page IDs and QIDs in one call | [Verified] |
| Example: `Facebook,_Inc.` → redirect → `Meta Platforms` (page_id 62420226, Q380); `Nonexistent Page XYZ 123` → `missing: true` | [Verified] |
| Covered by the same 2026 rate-limit regime | [Documented] |

## 4. Wikidata

| Fact | Status |
|---|---|
| `wbgetentities&sites=enwiki&titles=…` returns QID, sitelinks, claims. `Wuthering_Waves` → Q117750031, jawiki title `鳴潮` | [Verified] |
| jawiki pageviews for `鳴潮` via the per-article API work with the sitelink title | [Verified] |
| WDQS SPARQL (`query.wikidata.org/sparql`) answers a simple P31 query in 0.64 s | [Verified] |
| Wikidata structured data (labels, descriptions, claims) is CC0 | [Documented] |
| WDQS has a 60 s query timeout and its own usage limits | [Documented] |

## 5. Content licensing boundaries

| Content | License | Policy for this project |
|---|---|---|
| Pageview numbers (API, dumps) | CC0 | Use freely; credit Wikimedia anyway |
| Wikidata labels, descriptions, claims | CC0 | Preferred source for topic text |
| Wikipedia article text and extracts | CC BY-SA 4.0 | Do not copy into the product in MVP; link out instead |
| Commons images | Per-file licenses | Not used in MVP |
| "Wikipedia" name and logos | Wikimedia trademarks | No logos; state "not affiliated with the Wikimedia Foundation" |

## 6. Things we deliberately do not use

- Third-party analytics sites (WikiShark, pageviews.wmcloud.org, etc.): no scraping.
- Wikimedia Enterprise APIs: not needed for pageviews.
- Any paid or LLM API.
