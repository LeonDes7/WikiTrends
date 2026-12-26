# Design Document

## Overview

**Verdict: V2 is feasible at $0/month.** The gates in `tasks.md` still apply before Spec 08,
including the browser test and the open V1 items below.

Audit date 2026-12-25 at commit `2fcf81b`, reconciled the same day at `f2f50ce`. Labels: **[File]** repository contents, **[Live]**
observed by request, **[Docs]** provider documentation (limits read 2026-12-24), **[Est]**
calculation, **[Pending]** not verified.

Key decisions:

| #   | Decision                                                       | Reason                                                                                 |
| --- | -------------------------------------------------------------- | -------------------------------------------------------------------------------------- |
| K1  | Leaderboard from the Top_Source only                           | 7 requests per week; no dumps, no topic list                                           |
| K2  | Develop on a `v2` branch; merge at cutover                     | V1's daily job checks out `main`, so V2 commits there would change production          |
| K3  | One client-rendered article route                              | 44,066 distinct titles were seen in 54 weeks [Live], above the Pages 20,000-file limit |
| K4  | Browser-direct article series, proxy only as approved fallback | No server or quota to run                                                              |
| K5  | Separate `v2lake-` snapshot prefix and isolated preview   | V1 cannot read or prune V2 data                                                        |

## Audit Ledger

### Verified

| Finding                                                                                                        | Evidence                     |
| -------------------------------------------------------------------------------------------------------------- | ---------------------------- |
| Specs 01-06 code exists: ingestion, dbt warehouse, export, site, daily refresh                                 | [File]                       |
| 240 Python tests pass, 1 live test deselected; ruff and mypy clean (Windows)                                   | [Live]                       |
| V1 is deployed at `wikitrends.pages.dev`: 958 topics, 1 missing, data through 2026-12-24, built from `0996cea` | [Live]                       |
| Repository is public; snapshots are releases in the same repository                                            | [Live]                       |
| Three `lake-*` snapshots: 39, 14 and 14 assets; 56.4, 6.0 and 5.3 MB                                           | [Live]                       |
| Backfill run took 16.7 min, manual daily run 17.2 min                                                          | [Live]                       |
| `main` enables a daily schedule `0 7 * * *`                                                                    | [File]                       |
| CSP has `connect-src 'self'`, which blocks browser calls to Wikimedia                                          | [File] `web/public/_headers` |

### V1 defect ledger

| Status | Severity | Finding | Evidence |
|---|---|---|---|
| Closed (root cause) | High | Scheduled run `51800411481` failed with exit 4: `DataQualityError: daily ingestion did not complete a date`. The check in `ingest/commands.py` raises it when a unified daily run ingests no new date; the manual run had already published 2026-12-24 | Owner-supplied log excerpt (not viewed by Kiro); [File] `ingest/commands.py` |
| Resolved | High | Restore of `lake-20261225T045839Z-f85fba`. Owner reports 41 files and 6,131,574 bytes. The public manifest lists 72 files and 67,613,253 bytes (13 blobs stored in this snapshot; the release has 14 assets totaling 5,329,509 bytes, including the manifest). Reconciled by five-prefix restore | Spec 12 audit |
| Closed | Medium | The canonical tag `v1.0.0` now exists on `origin` at `f2f50ce` | [Live] |
| Open | Medium | That scheduled run started 14:33 UTC for a 07:00 schedule | [Live] |
| Open | Low | Launch checkboxes in the Spec 06 `tasks.md` and in `DEPLOYMENT.md` remain unchecked although the site is live | [File] against [Live] |
| Fixed in `f2f50ce` | High | Web category test parsed 7 of 14 categories; it now parses the YAML with the `yaml` dev dependency (2.9.1) | [File]; [Live] CI run `51841786206`, all seven jobs green including `web` |
| Fixed in `f2f50ce` | Medium | `DEPLOYMENT.md` said nothing was deployed and workflows were manual | [File] |

Confirmed cause of the exit 4 (owner-supplied log, 2026-12-25): `DataQualityError: daily ingestion did not
complete a date`. The 04:42 UTC manual run had already published 2026-12-24, so the 14:33 UTC scheduled run
had no new date to ingest. A rerun on an already published day fails the same way; this is by design, and
the cron schedule is not a fix for it.

**Live V1 production deployment (owner-supplied, not verified by Kiro).** Cloudflare Pages deployment ID `959389f4-39bc-4623-aef3-41d64c38e317`, serving build commit `0996cea` [Live: `freshness.json` reports git_sha `0996cea9e0f20a44a9b129632d878c7fb877bec3` at the time of this recheck]. This is the rollback target for Phase 3 cutover.

**Tags.** `v1.0.0` is the only canonical V1 tag. An annotated tag named `v1` also exists on
`origin`, pointing at `f2f50ce` [Live]; this plan does not use it, delete it or move it.
`v1.0.0` marks `f2f50ce` and its message records the live build `0996cea` [Live]. The commits
between them change the schedule, a test, a dev dependency and `DEPLOYMENT.md` [File].

### Contradicted assumption

The brief lists D-S1, D-S2 and D-S3 as open. The repository records all three as resolved for V1
[File, Spec 06 tasks and `DEPLOYMENT.md`]: public repository with one daily run; repository URL as
User-Agent contact; snapshots in the same repository. This spec asks only for V2 reconfirmation.

### Unverified items and what resolves them

| Item                                                                 | Needed                                                          |
| -------------------------------------------------------------------- | --------------------------------------------------------------- |
| Cause of the scheduled failure                                       | Run 51800411481 log (signed-in access) or its job summary       |
| Actions variables and secrets (`WIKITRENDS_*`, Cloudflare)           | Repository settings                                             |
| Pages project name, upload mode, monthly build count, preview limits | Cloudflare dashboard                                            |
| Spending limit is zero; failure e-mails arrive                       | GitHub billing and notification settings                        |
| Snapshot contents restore correctly                                  | A restore of the latest `lake-*` release                        |
| Browser behaviour (CORS, CSP, preflight)                             | A test page on a `pages.dev` preview                            |
| Web checks on Windows (Linux `web` job is green at `f2f50ce`) | `pnpm check && pnpm test && pnpm build` |
| Untracked `Spec0*-Review.txt`, `Web-Packet.txt`                      | Not used; owner to say if authoritative                         |

## Source Feasibility

**Coverage [Live]** (`research/spec07_top_coverage.csv`): 378 consecutive days, 2025-12-08 to
2026-12-20, about 54 requests/minute. 378 of 378 returned 200, zero 429s, 998-1,000 rows per day,
962-991 after namespace filtering, mean 56 KB. Unique titles per week: 2,218 to 2,615 (median
2,370), so 1,000 ranks are always fillable.

**Caveats.** Older periods have gaps: 7.2 % of 2015-16 days returned 404 on first try, and
2025-01-01 was missing on 2026-12-24 [Live, `DATA_SOURCES.md`]. The most recent day can be absent
(2026-12-25 returned 404 during that day). The path has no `agent` parameter, so how the list
treats automated traffic is [Pending]; likely bot entries have been observed.

**Policy.** 200 requests/minute for identified clients [Docs]; 429s seen near 130/minute [Live,
2026-12-24]. Reuse `WikimediaClient`: 60/minute, concurrency 1, shared backoff.

### Article lookups

| Check                                                    | Result                                       |
| -------------------------------------------------------- | -------------------------------------------- |
| `GET` per-article with a `pages.dev` Origin              | 200, `access-control-allow-origin: *` [Live] |
| `OPTIONS` preflight on per-article with `api-user-agent` | 405 from curl [Live]                         |
| Action API with `origin=*`                               | 200, `access-control-allow-origin: *` [Live] |

A plain `GET` with no custom headers needs no preflight and should work. Wikimedia asks browser
code to send `Api-User-Agent`, which forces a preflight that failed here. This must be tested in a
real browser. If it fails, the options are a plain `GET` (identified only by Origin; owner
accepts) or a proxy.

| Option                       | For                                       | Against                                                                               |
| ---------------------------- | ----------------------------------------- | ------------------------------------------------------------------------------------- |
| Browser-direct (recommended) | $0, no server, each visitor has own limit | Depends on CORS; cannot set User-Agent; visitor IP reaches Wikimedia                  |
| Pages Function proxy         | Sets User-Agent, shared cache             | 100,000 requests/day free [Docs]; all traffic shares our rate limit; adds server code |

Browser-direct changes a V1 promise ("visitors never cause a request to Wikimedia"). The owner
must approve, and the privacy text and CSP change with it. Minimum directive, confirmed in a live production-origin test (owner-supplied, 2026-12-25): `connect-src 'self' https://wikimedia.org https://en.wikipedia.org`. Enforcement on the deployed V2 origin is still pending.

### Browser verification results

**Local run, 2026-12-25.** Real browsers (Playwright Chromium 161.0.8219.4, Firefox 162.0.1,
WebKit 27.2), page served from `http://127.0.0.1:<port>` with a test CSP, live Wikimedia requests.
Script and raw results: `research/spec07_browser_check.cjs` and `.json`. **No `pages.dev` preview
was deployed** (no Cloudflare access), so task 3.1 stays open.

| Host | `GET` | Custom header | Preflight (Chromium) | Result, all three browsers | CORS headers (Chromium) |
|---|---|---|---|---|---|
| `wikimedia.org` | per-article | none | none | 200 | origin `*`, methods `GET,HEAD` |
| `wikimedia.org` | per-article | `Api-User-Agent` | 405 | **Blocked** | none on preflight |
| `wikimedia.org` | per-article, unknown title | none | none | 404, readable | origin `*` |
| `en.wikipedia.org` | `/w/api.php?origin=*` | none | none | 200 | origin `*` |
| `en.wikipedia.org` | `/w/api.php?origin=*` | `Api-User-Agent` | 200 | 200 | origin `*`, headers `api-user-agent` |

- With `connect-src 'self'`, every request was blocked in all three browsers.
- With `connect-src 'self' https://wikimedia.org https://en.wikipedia.org`, all requests without
  custom headers succeeded. No redirects occurred.
- Preflight status was captured in Chromium only; Firefox and WebKit showed the same outcomes.

**Consequence:** browser-direct article series work if the per-article request sends no custom
header. That request therefore cannot carry `Api-User-Agent`. No proxy is needed on this evidence.

### Live Pages verification (owner-supplied, 2026-12-25)

Source: owner's report. Browser: Chromium 138.0.7204.0, with DevTools Protocol network events. An
HTTPS proxy with certificate errors ignored was in use; CSP and CORS were still enforced. Kiro has
not reproduced these results. The local run above used Chromium 161 on localhost.

| Check | Origin | Result | Evidence |
|---|---|---|---|
| Production CSP | `wikitrends.pages.dev` | PASS | HTTP 200; `connect-src 'self'`; all three Wikimedia attempts blocked by CSP; content stayed rendered |
| Per-article, no custom header | `wikimedia.org` | PASS for host; superseded for project | First report used `en.wikipedia.org` in the path. Not relied on; the corrected `en.wikipedia` run below is the evidence |
| Per-article with `Api-User-Agent` | `wikimedia.org` | FAIL (CORS) | Preflight HTTP 405 with no allow-origin; GET not sent; `TypeError: Failed to fetch`; not a CSP block |
| Action API, `origin=*` | `en.wikipedia.org` | PASS | HTTP 200; `access-control-allow-origin: *`; no preflight; page ID 9228 for Earth |

**Corrected run (owner-supplied, 2026-12-25).** Headless Chromium 138.0.7204.0 on Linux, Playwright
1.62.0. The version was confirmed through CDP `Browser.getVersion` and Playwright. Origin
`v2.wikitrends.pages.dev` is a Cloudflare 404 placeholder with no CSP. Endpoint: per-article, project
`en.wikipedia`, Earth, 2026-12-01 to 2026-12-07. The HTTPS proxy ignored certificate errors; CSP and CORS
enforcement stayed on.

| Check | Result | Evidence |
|---|---|---|
| Per-article, no custom header | PASS | GET 200; `access-control-allow-origin: *`; methods `GET,HEAD`; expose `etag`; 7 daily records; project `en.wikipedia`; no preflight |
| Per-article with `Api-User-Agent` | Expected failure confirmed | OPTIONS 405; no CORS headers; Chromium prevented the GET |
| Production `wikitrends.pages.dev` | PASS | HTTP 200; `connect-src 'self'`; both corrected attempts blocked by CSP; content rendered |

**External destination audit (Kiro, 2026-12-25).** The V2 lookup code does not exist yet, so the V2
audit cannot run. The non-test V1 web source has one runtime request, `fetch("/data/v1/")`, on the same
origin. It also contains `https://en.wikipedia.org` in text and `http://www.sitemaps.org` as an XML
namespace. Neither is a page request, and navigation links are not governed by `connect-src`. The V2
audit stays open until lookup code is written.

**Open items and caveats**

- Resolved: the original per-article check used project `en.wikipedia.org`. The corrected rerun used
  `en.wikipedia`, the verified value. See Corrected run below.
- `v2.wikitrends.pages.dev` currently serves a Cloudflare 404 placeholder with no CSP. The deployed
  V2 UI has not been tested, so the actual V2 CSP has not been enforced anywhere.
- Deployed V2 UI checks are pending: search and article rendering, the failed-lookup error panel,
  retry after simulated network failure, the external Wikipedia link, navigation and dashboard use,
  and production unaffected.

**Gate status matrix (2026-12-25).**

| Gate item | Status | Basis |
|---|---|---|
| Production CSP, `connect-src 'self'` | PASS | Owner-supplied, production origin |
| Per-article, no custom header, project `en.wikipedia` | PASS | Owner-supplied corrected run; 7 valid records |
| Per-article with `Api-User-Agent` | Expected failure confirmed | OPTIONS 405, no CORS headers |
| Action API, `origin=*`, `en.wikipedia.org` host | PASS | Owner-supplied first report |
| Deployed V2 preview UI (CSP, search, rendering, error panel, link, navigation) | PASS on the workers.dev preview (2026-12-25), with a home-page caveat | See Live preview verification |
| Failure and retry recovery | PASS for simulated network failure (2026-12-25) | See Live preview verification |
| Production unaffected by V2 work | PASS at probe time (2026-12-25); recheck at cutover | V1 build `0996cea`, CSP `connect-src 'self'` |
| Lookup-host audit of V2 code | PASS for hosts, headers, credentials and redirects (commit `3e154e5`, branch `v2`). Low findings L1 to L3 open | See Lookup-host audit |
| Snapshot restore reconciliation, `lake-20261225T045839Z-f85fba` | Reconciled in Phase 12A | Public manifest 72 files and 67,613,253 bytes; owner reports 41 files and 6,131,574 bytes |
| Live Cloudflare deployment ID | RECORDED, owner-supplied, unverified | `959389f4-39bc-4623-aef3-41d64c38e317`, build `0996cea` |

Task 3.1 stays open until the deployed V2 UI, failure and retry, and production-unaffected rows close.
Phase 3 cutover also needs the restore row closed.

### Lookup-host audit (2026-12-25)

Scope: `web/src/lib/lookup.ts`, `web/src/lib/lookup.test.ts` and `web/public/_headers` at commit
`3e154e5` on branch `v2`. Read with `git show`; the working tree and `main` were not changed.

| Item | Finding | Result |
|---|---|---|
| Runtime hosts | `https://en.wikipedia.org/w/api.php` (search and title resolution) and `https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/en.wikipedia/...` (daily views). No other host in V2 code | PASS |
| CSP `connect-src` | Exactly `'self' https://wikimedia.org https://en.wikipedia.org`, matching both runtime hosts | PASS (header text; enforcement still to test live) |
| Custom headers | `fetch` options contain no headers. No `Api-User-Agent` is sent; the test asserts the exact options object | PASS |
| Credentials | `credentials: "omit"` | PASS |
| Redirects | `redirect: "error"`, so a redirect fails instead of being followed | PASS |
| Action API CORS | `origin=*` added to every anonymous request | PASS |
| Input handling | Titles and search text encoded with `URLSearchParams` and `encodeURIComponent`; titles containing `\|` rejected; dates validated | PASS |
| Other network calls | Only `fetch` in V2 code; V1 `fetch("/data/v1/")` is same-origin. No XHR, beacon, WebSocket or EventSource | PASS |
| Other hosts in the tree | `example.org` in one test only; `localhost` as a build-time default site URL; XML namespaces (`w3.org`, `sitemaps.org`); navigation links, which `connect-src` does not govern | PASS |
| Rate handling | 429 and 503 hold the channel for at least 60 seconds; requests are spaced one second apart per host | PASS (L1 fixed in `29dea50`) |
| Cache | In-memory, 20 entries, 24-hour expiry; key includes title, range and end date | PASS (exceeds Requirement 7.5's one-hour minimum) |
| Changed files | Three files, all new or one-line. No workflow changes | PASS |

**Findings (Low; L1 fixed in `29dea50`, L2 and L3 open; none blocks the audit)**

- **L1.** `lookup.ts` honours `Retry-After` only on 429. A 503 with `Retry-After` is treated as a
  plain error, so the next request is not paced. Recommended fix: treat 503 like 429, with a
  regression test. This belonged to the failure and retry row. Fixed in `29dea50`.
- **L2.** Pageview and search responses have no size cap. The upstream APIs bound them, so this is
  accepted for now.
- **L3.** The test checks the header text in `public/_headers`. Enforcement on the built and deployed
  V2 origin, including the script-hash rewrite in `astro.config.mjs`, is still to be verified live.

**Result:** lookup-host audit PASS. Task 3.1 stays open for the deployed UI, failure and retry, and
production-unaffected checks.

### V2 lookup UI preview readiness (2026-12-25)

Branch `v2`, commit `29dea50` (`feat: add V2 article lookup UI and respect Retry-After on 503`), built on `3e154e5`.

| Item | Status | Basis |
|---|---|---|
| Commit on `v2` | VERIFIED | `git cat-file` and branch containment (Kiro) |
| Changed files | VERIFIED: 7 files, 289 insertions, 3 deletions (`ArticleLookup.tsx`, `article.astro`, `index.astro`, `about.astro`, `lookup.ts`, `lookup.test.ts`, `lookup.spec.ts`) | `git diff --stat` (Kiro) |
| Preview artifact `.cache/v2-preview-29dea50.zip` | VERIFIED: 49 entries, 359,930 bytes | Local file (Kiro) |
| L1: honour `Retry-After` on 503 | VERIFIED in code: 429 and 503 both enter the rate-limit branch | `lookup.ts` at `29dea50` (Kiro); pacing behaviour per owner report |
| Unit tests | 69 of 69 passed | Owner-reported; not re-run by Kiro |
| Playwright tests | 2 of 2 passed, with mocked responses | Owner-reported; no live network |

**Not verified by this record:** the live deployment at `v2.wikitrends.pages.dev`, CSP enforcement on the deployed origin, live Wikimedia lookups, failure and retry against live services, and production being unaffected. Mocked tests cover none of these.

**Status:** superseded by the live verification below. Phase 3 restore counts were reconciled in the [Spec 12 audit](../../../../.kiro/specs/12-operations-production-migration/restore-reconciliation.md).

Superseded: Task 3.1 was closed by the live verification below.

### Live preview probe (2026-12-25, Kiro)

No preview result was supplied with this request, so none is recorded. Kiro probed the live origins with `curl`.

| Check | Result |
|---|---|
| `https://v2.wikitrends.pages.dev/` and `/article/` | HTTP 404, Cloudflare placeholder, no CSP header. **V2 preview is not deployed.** |
| CSP enforcement on the V2 origin | NOT TESTABLE: no V2 application is served |
| Live lookup without `Api-User-Agent` from the V2 origin | NOT RUN: no V2 page to run it from |
| Error panel and retry | NOT RUN |
| V2 freshness path | HTTP 404 |
| V1 production `https://wikitrends.pages.dev/` | HTTP 200; CSP `connect-src 'self'`; `freshness.json` reports `git_sha` `0996cea9e0f20a44a9b129632d878c7fb877bec3`, `latest_complete_date` 2026-12-24, `topic_count` 958. Observed unchanged |

Task 3.1 remains open. A deployed V2 preview is needed before any of the four checks can run. V1 is observed unchanged, but this probe is one point in time, so it does not replace a recheck after any V2 deployment.

### Live preview verification (2026-12-25, Kiro)

Origin: `https://wikitrends-v2-preview.hingzhang47.workers.dev`, a Cloudflare Workers preview of `v2` commit `29dea50`. Spec 07 named a `pages.dev` preview, so this origin differs. The CORS result does not depend on the origin, because the API returns `Access-Control-Allow-Origin: *`. Browser: Playwright Chromium 161.0.8219.4 on Windows, headless, live Wikimedia. Scripts and raw results: `research/spec07_live_preview_check.cjs`, `research/spec07_live_preview_remaining.cjs`, and their `.json` outputs.

| Check | Result | Evidence |
|---|---|---|
| HTTP 200 on `/` and `/article/` | PASS | Both returned 200 |
| CSP enforcement, `connect-src 'self' https://wikimedia.org https://en.wikipedia.org` | PASS | Header matches on both pages. Negative control: a fetch to `example.org` was blocked with a CSP violation |
| Live lookup without `Api-User-Agent` | PASS | Search for Earth, select the result, daily views returned 200. Request headers are standard browser headers only. All seven Wikimedia requests were GET with no `api-user-agent` |
| Error panel | PASS | Request abort (simulated network failure) for Nvidia shows the alert `Could not load Nvidia. Check your connection and try again, or open Wikipedia directly.` with a Retry button |
| Retry | PASS | After the failure was lifted, Retry returned daily views 200, cleared the alert and rendered the chart |
| External Wikipedia link | PASS | `target=_blank`, `rel=noopener noreferrer`, opened `https://en.wikipedia.org/w/index.php?title=Earth` |
| Navigation | PASS | Rankings link returned 200 |
| Home or dashboard | PASS, with caveat | Home returned 200 with 637 characters of text. This preview has no ranking data; Rankings returned 380 characters. Data-backed dashboard checks belong to later specs |
| V1 production unchanged | PASS at probe time | `wikitrends.pages.dev` returned 200, CSP `connect-src 'self'`, build `0996cea`, latest date 2026-12-24, 958 topics |

**Caveats.** The failure was simulated with request aborts, not a real Wikimedia outage. The run was a single pass. The owner's earlier Linux Chromium 138 results remain on record. V1 was observed unchanged at this probe; recheck after any cutover.

**Task 3.1: closed 2026-12-25.** Phase 3 restore counts were reconciled in the [Spec 12 audit](../../../../.kiro/specs/12-operations-production-migration/restore-reconciliation.md).

**Browser lookup policy (decided 2026-12-25 from these results)**

- Omit `Api-User-Agent` from browser requests to Wikimedia. Use a simple GET with no custom headers.
- Use `origin=*` on anonymous Action API requests.
- Minimum V2 CSP directive: `connect-src 'self' https://wikimedia.org https://en.wikipedia.org`.
  V1 keeps `connect-src 'self'` and is unchanged.
- Lookup code audited 2026-12-25 (commit `3e154e5`, branch `v2`): no host beyond these two. No backend proxy is needed
  for the tested endpoints.

## Architecture

```mermaid
flowchart LR
   T[Top API] --> C[Collector] --> R[(raw daily)] --> D[(daily observations)]
  D --> K[Ranker] --> W[(weekly_leaderboard)]
  A[Action API] --> K
  W --> Q{validate} --> E[JSON] --> P[Astro build] --> S[Cloudflare Pages]
  R & D & W <--> G[(v2lake releases)]
  S --> B[Browser] -->|on demand| V[per-article API]
```

A weekly workflow runs Monday, with retries Tuesday and Thursday so late Sunday data and the
72-hour rule are covered. Each run is a no-op if the Week is already published.

## Components and Interfaces

| Component | Reuses                                                  | New                          |
| --------- | ------------------------------------------------------- | ---------------------------- |
| Collector | `WikimediaClient`, `top_api`, gap ledger, bronze writer | Week planning                |
| Ranker    | Python (`weekly/rank.py`); DuckDB SQL cross-check (Spec 09) | Ranking, movement and streak functions; no dbt project |
| Publisher | export contracts, gate, `SnapshotStore`                 | V2 schemas, `v2lake-` prefix |
| Site      | Astro, React, Tailwind, ECharts, table components       | Week picker, article route   |

Not reused: topic seeding, Wikidata categories, dump code.

### Ranking algorithm

1. Take the stored days of the Week. Drop excluded titles.
2. Group by title: `observed_views` = sum, `observed_days` = count, `best_daily_rank` = minimum,
   `avg_daily_rank` = mean rounded to 2 places.
3. Sort by the tie-breakers in Requirement 4.2 and keep 1,000.
4. Resolve titles through the Action API (budget below), store the mapping with the Week.
5. Join retained Weeks for movement and streaks.

### Request budgets (per weekly run, proposed)

Each budget is counted separately; unused requests in one cannot be spent in another. The current
client has one counter, so Spec 08 must add per-source budgets.

| Budget                | Base                                                   | Retry allowance | Hard cap | When exhausted                                           |
| --------------------- | ------------------------------------------------------ | --------------- | -------- | -------------------------------------------------------- |
| Top_Source            | 7 (one per day; later slots request only missing days) | 14              | 21       | Keep stored days; next slot resumes; apply Requirement 3 |
| Action API resolution | 20 (1,000 titles, 50 per request)                      | 10              | 30       | Publish with title matching and `unresolved`             |
| Top_Source, whole backfill (Spec 08) | 3 per day, 1,134 in total | n/a | 1,134 | Stop; the next run resumes from stored days |
| Action API resolution, whole backfill (Spec 08) | 1,000 requests | n/a | 1,000 | Remaining Weeks publish with `unresolved` |

Every attempt, including a retry after 404, 429, 5xx or a timeout, counts against its budget.
Pacing stays shared: 60 requests/minute across both hosts.

A renamed article appears under two titles in the source. Rows are not merged; rows sharing a page
ID are flagged `shared_page`, and movement uses the best-ranked previous row.

**Left censoring.** Retention starts somewhere, so `new` means "not seen in retained weeks" and
long streaks are lower bounds. Badges are fixed when a Week is published, so later pruning does
not rewrite them.

## Data Models

### Leaderboard record (`schema_version: 1`)

| Field                         | Type                                                         | Meaning                                                                |
| ----------------------------- | ------------------------------------------------------------ | ---------------------------------------------------------------------- |
| `article_id`                  | string                                                       | Source title with underscores                                          |
| `page_id`                     | int, null                                                    | Resolved at publication                                                |
| `canonical_title`             | string                                                       | Resolved title, else source title                                      |
| `week_start`                  | date                                                         | Monday, UTC                                                            |
| `rank`                        | 1-1000                                                       |                                                                        |
| `observed_views`              | int ≥ 0                                                      | Sum over observed days                                                 |
| `observed_days`               | 1-7                                                          |                                                                        |
| `best_daily_rank`             | int                                                          |                                                                        |
| `avg_daily_rank`              | number                                                       |                                                                        |
| `previous_rank`, `rank_delta` | int, null                                                    |                                                                        |
| `movement`                    | `new`, `returning`, `rising`, `falling`, `steady`, `unknown` |                                                                        |
| `streak_weeks`                | int ≥ 1                                                      |                                                                        |
| `streak_censored`             | bool                                                         |                                                                        |
| `flags`                       | string[]                                                     | `unresolved`, `shared_page`, `previous_week_unavailable`, `single_day` |

### Week and freshness metadata

`week_start`, `week_end`, `status` (`complete`/`incomplete`), `observed_dates`, `missing_dates`,
`delayed_dates` (recovered after first attempt), `left_censored` (true if fewer than 4 earlier
Weeks), `published_at`, `revision`, `run_id`, `git_sha`, `source`. An index file adds
`window_start`, `window_end`, `latest_week` and `withheld_weeks`.

### Article series (in the browser)

```ts
{
  requested: string;
  title: string;
  pageId: number | null;
  redirected: boolean;
  granularity: "daily" | "weekly" | "monthly";
  start: string;
  end: string;
  points: {
    date: string;
    views: number | null;
    complete: boolean;
  }
  [];
  fetchedAt: string;
  agent: "user";
  access: "all-access";
}
```

7/30/90 days use daily points; 1 year weekly and 3 years monthly, aggregated in the browser from
daily data (about 170 KB for 3 years [Est from 641 KB for 4,194 days]). A bucket with any null day
has `complete: false`. Null means "no value returned", which may be zero or missing. Former titles
are not combined; a renamed article's series starts at the rename.

### Storage and retention

| Data                     | Grain                            | Retention                                      | Size                                            |
| ------------------------ | -------------------------------- | ---------------------------------------------- | ----------------------------------------------- |
| Raw Top responses (gzip) | day                              | 62 weeks                                       | under 10 MB [Est]                               |
| Daily observations, Parquet (Spec 09; JSON.gz is the primary copy) | day x title | 62 weeks, under 434,000 rows | under 10 MB [Est] |
| `weekly_leaderboard`     | week × rank                      | 54 weeks, ≤ 54,000 rows                        | 13.0 MB JSON, 1.6 MB gzip [Live-data prototype] |
| Title resolution         | week × title                     | with its week                                  | under 3 MB [Est]                                |
| Published JSON           | week file (about 240 KB) + index | 54 weeks                                       | about 13 MB, about 60 files                     |
| V2 snapshots             | per run                          | 56 days, then 12 monthly, minimum 4, no yearly | under 500 MB [Est]                              |
| Browser cache            | article × range                  | 24 hours, 20 entries                           | a few MB                                        |
| Actions artifacts        | run                              | 1 day                                          |                                                 |

The 8 weeks beyond 54 give the oldest published Week some history on rebuild.

## Cost and Limits

| Service             | Projected use                                                                                          | Limit                                                                     |
| ------------------- | ------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------- |
| Actions minutes     | Weekly run 5-10 min [Est]; CI about 2.5 min per push [Live]; V1 about 520 min/month while active [Est] | Free for public repositories [Docs]; 6 h/job [Docs]                       |
| Actions schedule    | 3 per week                                                                                             | May be delayed or dropped; disabled after 60 days without activity [Docs] |
| Releases            | About 5 assets per weekly snapshot [Est]                                                               | 1,000 assets/release, < 2 GiB each, no total or bandwidth cap [Docs]      |
| Pages files         | About 100 [Est]                                                                                        | 20,000 files, 25 MiB each [Docs]                                          |
| Pages builds        | About 5/month                                                                                          | 500/month [Docs]; whether direct uploads count is [Pending]               |
| Pages requests      | Static                                                                                                 | Free, unlimited [Docs]                                                    |
| Wikimedia, pipeline | Weekly: Top_Source 7 (cap 21), Action API 20 (cap 30). One-off backfill, outside weekly budgets: 434 daily lists plus about 900 resolution requests, under 30 min [Est] | 200/min [Docs], we use 60 |
| Wikimedia, visitors | 1-2 requests per article opened                                                                        | 200/min per browser [Docs]                                                |

## Migration and Rollback

| Phase          | Actions                                                                                                       | Exit condition               | Rollback                                                                       |
| -------------- | ------------------------------------------------------------------------------------------------------------- | ---------------------------- | ------------------------------------------------------------------------------ |
| 0 Stabilize V1 | CI fixed (`f2f50ce`); `v1.0.0` tagged; scheduled failure cause confirmed (owner-supplied log); production deployment ID recorded (owner-supplied, build `0996cea`). Restore reconciled in Phase 12A. Preview browser evidence recorded in task 3.1 | Restore reconciled; preview check recorded | None needed |
| 1 Develop      | `v2` branch; V2 workflows manual only, gated by `WIKITRENDS_V2__ENABLED`; `v2lake-`                               | Offline tests pass           | Delete nothing; stop                                                           |
| 2 Preview      | Isolated preview, production target is existing `wikitrends` Pages project. Backfill and 2 weekly runs                                                               | Acceptance checklist signed  | Disable V2 variable                                                            |
| 3 Cutover      | Disable V1 schedule, merge `v2`, deploy to production, enable weekly schedule                                 | Checks pass on the live site | Re-promote the recorded V1 deployment, revert the merge, re-enable V1 schedule |
| 4 Observe      | 4 weekly runs                                                                                                 | All green, owner sign-off    | As phase 3                                                                     |
| 5 Retire | Remove V1 workflows and category and static topic pages' source; archive V1 specs | Owner approval | Restore code from tag `v1.0.0` |
| 6 Clean up (separate, optional) | Delete only the V1 operational data named in a new owner authorization | Inventory reviewed and authorization recorded | **None for deleted data** |

**Cutover gate (phase 3).** [Spec 12 audit](../../../../.kiro/specs/12-operations-production-migration/restore-reconciliation.md) reproduced 72 files / 67,613,253 bytes in full and 41 / 6,131,574 with five prefixes. The 14 release assets / 5,329,509 bytes include only new blobs and the manifest. Cutover remains TBD. Cutover also needs the deployed V2 preview UI checks (Spec 07 task 3.1). The live deployment ID is recorded below. Spec 08 development is not blocked by the restore figures.

Scheduled workflows run only from `main`, so the V2 schedule cannot fire before cutover. Rollback
re-enables code and deployments, and no rollback step deletes anything. V1 data is stale by the days
spent on V2, and V1's catch-up is capped at 14 days, so a later rollback needs a manual backfill.
Cloudflare keeps the 100 most recent deployments [Docs].

### V1 operational data cleanup (phase 6)

- **In scope when authorized:** V1 `lake-*` snapshot releases with their `lake-*` tags, V1 Actions
  caches and V1 Pages deployments that are no longer a rollback target.
- **Never in scope:** Git history, `v1.0.0`, archived V1 specs, and anything with the `v2lake-`
  prefix.
- **Before authorization:** phase 4 is signed off; list each item with its size and date; record
  what the owner authorizes. Approval to retire workflows (phase 5) is not approval to delete data.
- **Standing approvals do not count.** The general delegation in `AGENTS.md` does not authorize
  this deletion.
- **Effect:** after deletion, rolling back to V1 restores code only. Its data needs a new
  backfill, and V1 run history is lost unless a copy was downloaded first.

## Correctness Properties

### Property 1: Missing days add nothing

For any set of failed days, no observation or view total includes them.
**Validates: Requirements 2.3, 4.5**

### Property 2: Replay and duplicate invariance

For any order and repetition of the same stored responses, the Weekly_Leaderboard content is
identical.
**Validates: Requirements 2.5, 4.6**

### Property 3: Completeness status

For any stored-day set and evaluation time, the Week is complete, incomplete or withheld exactly as
Requirements 3.1-3.3 state.
**Validates: Requirements 3.1, 3.2, 3.3**

### Property 4: Ranking matches a reference

For any generated daily lists, ranks are unique and consecutive, follow the tie-breakers and
exclude listed titles.
**Validates: Requirements 4.1, 4.2, 4.3, 4.4**

### Property 5: Movement and streaks

For any history of published and unpublished Weeks, movement, previous rank and streak fields
follow Requirement 5 and published records never change.
**Validates: Requirements 3.4, 5.1, 5.2, 5.3, 5.4, 5.5, 5.6, 5.7**

### Property 6: Bounded publication

For any number of weekly runs, at most 54 Weeks and 54,000 records are published.
**Validates: Requirements 8.1**

### Property 7: Gaps stay null

For any response with absent dates, the series holds null for them and marks their buckets
incomplete.
**Validates: Requirements 7.2**

### Property 8: Rollback keeps everything

For any failure in upload, restore or cutover, the previous valid snapshot and deployment remain
available and nothing is deleted. No automated path deletes V1 data without a recorded
authorization.
**Validates: Requirements 8.5, 10.3, 10.5**

## Error Handling

| Failure                            | Behaviour                                                         |
| ---------------------------------- | ----------------------------------------------------------------- |
| Day 404 (delayed or missing)       | Record, retry on later slots, apply Requirement 3                 |
| 429/5xx burst                      | Shared backoff; stop at the request budget; resume next slot      |
| Malformed payload                  | Store under `rejected/`, treat day as missing                     |
| Duplicate observations             | Latest successful request wins                                    |
| Partial 54-week backfill           | Publish only weeks that qualify; site shows actual window; resume |
| Resolution failure                 | Publish with title matching and `unresolved`                      |
| Snapshot upload or restore failure | Previous valid snapshot stays; job fails                          |
| CORS or CSP block                  | Error panel and article link; leaderboard unaffected              |
| Failed cutover                     | Phase 3 rollback                                                  |

## Testing Strategy

Offline pytest with `fake_wikimedia`; Hypothesis, at least 100 examples, for Properties 1-6 and 8;
Vitest (with generated cases) for Property 7; DuckDB checks for grains (Spec 09); Playwright for the CSP, error
panel and article route; a preview-site browser check for real CORS; one opt-in live smoke test.

## Dependencies and Open Decisions

### Decision log (2026-12-25)

Decided by Kiro at the owner's request, under the standing delegation recorded in `AGENTS.md`
(2026-12-24). The owner may override any entry. Nothing here has changed code or production.

| ID | Decision | Condition or limit |
|---|---|---|
| D-S1 | **Keep** the public repository. V2 workflows are manual on the `v2` branch; the weekly schedule is enabled only at cutover | Spending stays disabled. The V1 daily schedule is unchanged until cutover |
| D-S2 | **Keep** `https://github.com/LeonDes7/WikiTrends` as the User-Agent contact for the pipeline | Browser requests are covered by V2-1 |
| D-S3 | **Same repository** for V2 snapshots, prefix `v2lake-`, built-in `GITHUB_TOKEN` | No personal access token |
| V2-1 | **Conditionally approve** browser-direct plain `GET` lookups and the matching privacy text | Live-origin connectivity passed (owner-supplied, 2026-12-25). OD-12-1 approved conditionally. Keep disclosure, CSP restricted to wikimedia.org and en.wikipedia.org, shared 60/min pacing and Retry-After handling. Repeat the live probe on production. A proxy needs a separate decision |
| V2-2 | **Retire** category and static topic pages only after four green weekly runs and owner sign-off (OD-12-8) | Preserve Git history, tag `v1.0.0` and archived V1 specs. Keep V1 operational snapshots and data only for rollback and observation; remove obsolete ones only after explicit post-cutover authorization |
| V2-3 | **Publish** a Week with 5 or 6 of 7 days as `incomplete` after 72 hours, listing missing dates | Fewer than 5 days is withheld |
| V2-4 | **Flag** suspected bot traffic; exclude only titles listed in the versioned exclusion file | No silent or heuristic removal |

### Verification status

| Check | Status | What was actually verified |
|---|---|---|
| Browser check (task 3.1) | **Partially verified**: corrected per-article and production CSP checks passed (owner-supplied, 2026-12-25). Deployed V2 UI and failure recovery pending | See Live Pages verification |
| Run `51800411481` log (task 2.2) | **Root cause confirmed** from an owner-supplied excerpt; Kiro could not view the log itself | Exit 4, `daily ingestion did not complete a date`; matches `ingest/commands.py` |
| V1 snapshot restore (task 1.3) | **Not run** | Release list, asset counts and sizes only |
| Web checks on Windows (task 1.3) | **Not run** | Linux `web` job green in CI run `51841786206` |
| `v1.0.0` tag (task 2.3) | **Verified** | Annotated tag on `origin` at `f2f50ce`; message records live build `0996cea` |
| Live deployment id (task 2.3) | **Recorded, owner-supplied, not verified by Kiro**: `959389f4-39bc-4623-aef3-41d64c38e317`, paired with build `0996cea` | No Cloudflare access on this machine; the build commit was rechecked live against `freshness.json` |
| Actions variables, billing, notifications, Pages settings (tasks 1.1, 1.2) | **Not checked** | None |

## Exclusions

AI summaries, news APIs, accounts, watchlists, mandatory categories, permanent tracking of every
discovered article, daily or real-time reporting, and any V1 data deletion during Specs 07 and 08
(later cleanup follows phase 6 only).
