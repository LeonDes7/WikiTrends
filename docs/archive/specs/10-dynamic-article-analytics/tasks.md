# Implementation Plan

## Overview

Spec 10 completes V2 article analytics in `web/`. Every task is offline: mocked fetch, fake timers, fixtures and mocked Playwright routes. The tasks follow the owner decisions OD-10-1 to OD-10-6 in `design.md`, approved before implementation started. V1 routes, data and workflows do not change.

## Tasks

- [x] 1. Bucket completeness
  - [x] 1.1 Extend `Point` in `lookup.ts` with `partial`, `observedDays` and `expectedDays`, and mark Buckets that extend beyond the range as partial and incomplete
    - _Requirements: 1.1, 1.3, 1.4_
  - [x] 1.2 Draw partial and incomplete Buckets as gaps in the chart and table
    - _Requirements: 1.2_
  - [x] 1.3 Write the bucket completeness property test
    - **Property 17: Bucket completeness**
    - **Validates: Requirements 1.1, 1.2, 1.4**

- [x] 2. Error classification
  - [x] 2.1 Add `LookupFailure` with the seven kinds, and map HTTP status, transport errors, contract failures and oversize bodies to one kind each
    - _Requirements: 2.1, 2.5_
  - [x] 2.2 Update the failure panel so each kind shows its message and its retry rule, and keep the Wikipedia link
    - _Requirements: 2.2, 2.3, 2.4_
  - [x] 2.3 Write the error classification property test
    - **Property 18: Error classification**
    - **Validates: Requirements 2.1, 2.3**

- [x] 3. Shared pacing
  - [x] 3.1 Replace the two per-host queues with one Shared_Limiter for both hosts, and apply the 429 and 503 pauses to the whole queue (OD-10-2)
    - _Requirements: 3.1, 3.3, 3.4, 3.5_
  - [x] 3.2 Write the shared pacing property test with fake timers
    - **Property 19: Shared pacing**
    - **Validates: Requirements 3.2, 3.3**

- [x] 4. Size limits and validation
  - [x] 4.1 Check `Content-Length` before parsing, and stop reading at the cap for responses that have none (OD-10-6)
    - _Requirements: 4.1, 4.2_
  - [x] 4.2 Validate each response against its contract: titles, page IDs, namespaces, timestamps and non-negative integer views
    - _Requirements: 4.3_
  - [x] 4.3 Write the size bound property test
    - **Property 20: Size bound**
    - **Validates: Requirements 4.1, 4.2**

- [x] 5. Article chart
  - [x] 5.1 Write `web/src/lib/articleSeries.ts`, which computes chart points with gaps and reuses `seriesSummary()` from `series.ts`
    - _Requirements: 5.1, 5.2_
  - [x] 5.2 Add a lazy React chart island that uses the renderer adapter (OD-10-1). Under approved OD-10-1 A, make the type-only change in `echartsRenderer.ts` and keep the V1 tests passing
    - _Requirements: 5.1, 5.4_
  - [x] 5.3 Add the table with observed day counts and status, and run axe-core on the article page with a mocked article
    - _Requirements: 5.3, 5.5_

- [x] 6. Article comparison
  - [x] 6.1 Write `web/src/lib/articleCompare.ts`, which parses and serializes up to three distinct `titles` in the article route query (OD-10-4)
    - _Requirements: 6.1_
  - [x] 6.2 Align series on the union of dates, in absolute and normalized mode, and show each resolved title
    - _Requirements: 6.2, 6.3, 6.4_
  - [x] 6.3 Write the comparison alignment property test, and test that the V1 `/compare/` output does not change
    - **Property 21: Comparison alignment**
    - **Validates: Requirements 6.2, 6.3**
    - _Requirements: 6.5_

- [x] 7. Search paging
  - [x] 7.1 Add `sroffset` paging with a load-more control and duplicate removal (OD-10-5)
    - _Requirements: 7.1, 7.2, 7.3_
  - [x] 7.2 Test paging, duplicate removal, end-of-results and failure messages with mocked search pages
    - _Requirements: 7.4_

- [x] 8. Cache
  - [x] 8.1 Store the 24-hour article cache in IndexedDB with a 20-entry bound and a memory fallback (OD-10-3)
    - _Requirements: 8.1, 8.2, 8.3, 8.4_
  - [x] 8.2 Write the cache bounds property test
    - **Property 22: Cache bounds**
    - **Validates: Requirements 8.1, 8.2**

- [x] 9. Identity and redirects
  - [x] 9.1 Key series by the resolved title, keep the redirect notice, and test that former-title history is not merged
    - _Requirements: 9.1, 9.2, 9.3_

- [x] 10. Verification
  - [x] 10.1 Run Vitest, eslint, prettier, `astro check` and the build in Ubuntu CI and locally on Windows (owner accepted), with no live request
    - _Requirements: 10.1_
  - [x] 10.2 Run the mocked Playwright tests and the axe-core checks for the article page and the comparison view
    - _Requirements: 5.5, 10.1_
  - [x] 10.3 Compare the V1 paths with `main` to confirm no V1 route, data file or workflow changed
    - _Requirements: 10.2_

## Local evidence and CI scope

- Windows verification passed all five web commands, including 88 Vitest tests. Properties 17 through 22 use seeded inputs and fake timers.
- Eight mocked desktop and mobile Chromium tests passed. The article and normalized comparison views passed axe WCAG A and AA checks. Reload reused IndexedDB and blocked storage fell back to memory.
- Browser network assertions verified that the renderer and zrender were absent from the homepage, rankings and search-only views. The compiled renderer matched the base commit.
- The V1 comparison path is unchanged. No route, public file, dependency or workflow changed relative to `9635432`. Earlier V2 homepage, About, article route and CSP changes predate Spec 10.
- Task 10.1 uses the existing Ubuntu web CI job plus the local Windows run. The workflow has no Windows web job. The Python matrix is separate. The owner requires existing workflows to stay unchanged.

## Notes

- Live requests, production enablement and the Spec 07 V2-1 approval are outside this spec.
- Spec 10 completion does not authorize cutover. The Phase 3 snapshot restore reconciliation for `lake-20261225T045839Z-f85fba` still gates cutover.

### Audit at c2da229 (2026-12-25)

Historical review before owner acceptance: **Spec 10 was not complete.** The eight deliverables are satisfied. Task 10.1 and task 10.3 are open.

- Commit `c2da229af728256712aa7371adee52169af74761` on branch `v2`. CI run `51877585660` is completed with conclusion success. All seven jobs passed: `web`, `python (ubuntu-latest)`, `ingestion-dry-run`, `secrets`, `python (windows-latest)`, `workflows`, `dbt`. Verified through the GitHub API.
- OD-10-1 to OD-10-6 are recorded as approved in `design.md`, option A each.

Deliverables, checked against the code and tests at `c2da229`:

1. Bucket completeness: `buckets()` in `articleSeries.ts` marks a bucket partial when its span leaves the range, and complete only when no day is missing. `chartPoints()` draws partial buckets as gaps. Test 17.
2. Seven error kinds: `FailureKind` in `lookupTransport.ts`, mapped in `channel()` and `daily()`. `FailurePanel` shows retry only for `network`, `unavailable` and `rate_limited`. Test 18.
3. Shared pacing: one `channel()` serves both hosts, spaced at one request per second, so at most 60 requests in any rolling minute. A 429 pauses the whole queue for at least 60 seconds. Test 19.
4. Streaming caps: `bounded()` rejects a `Content-Length` above the cap, and stops reading when the stream passes it. Limits are 256 KB for search and 1 MB for pageviews. Test 20.
5. Lazy trend chart: `ArticleChart` loads `echartsRenderer` through a dynamic import. The only change to a V1 file is the type change approved under OD-10-1, which is type-only. Playwright test `keeps charts lazy`.
6. Dynamic comparison: `articleCompare.ts` parses and serializes up to three distinct `titles`. Test "shares distinct Unicode titles".
7. Search pages: ten results per page, `sroffset` continuation, duplicates removed across pages, and an "All results shown" message at the end. Test "uses ten-result pages".
8. Cache: IndexedDB store `wikitrends-articles`, 24-hour lifetime, 20 entries, with memory fallback when storage fails. Test 22, plus the Playwright reload test.

Items at the time of review:

- **10.1 (not satisfied).** The task requires CI on Linux and Windows. The `web` job in `ci.yml` runs on `ubuntu-latest` only. The Windows web run was local, as the notes say. Owner decision: add a Windows web job (changes `ci.yml`, which the owner has asked to keep unchanged), or accept the local Windows run as evidence.
- **10.3 (not satisfied, unchecked).** `index.astro` and `about.astro` differ from `main`. Commit `29dea50` added a link to `/article/` on the V1 homepage and rewrote a V1 paragraph about browser searches. The spec requires V1 routes to stay unchanged. Owner decision: revert both pages on `v2`, or move the link and text behind a V2 build flag. Spec 11 proposes the flag.
- **10.2 (satisfied by local evidence, not CI).** The notes record eight Playwright tests passing on Chromium, and axe-core checks on the article and comparison views. CI does not run Playwright (`ci.yml` has no e2e step), so these checks are not repeated in CI.
- **Partial comparison failure.** In `ArticleLookup.tsx`, `open()` keeps loaded series only when every title loads. If one title fails, the others are dropped from the chart. This is not a listed requirement, but it is a defect in the comparison feature. Fix in a later change.

## Owner resolution and Spec 11 follow-up

- **10.1 accepted.** The owner accepted Ubuntu CI plus local Windows web verification. Keep `ci.yml` unchanged.
- **10.3 resolved under OD-11-6.** The homepage and About match `main`. The flag-off build matches the reference output including V1 routes and synthetic data. Only flagged builds add weekly and article URLs to the sitemap.
- **Partial comparison failure resolved.** Each title reports its own result. A temporary failure offers a retry for that title while successful series remain visible. Unit and mocked Chromium tests cover partial success and recovery.

### Closure (commit cfb5011, 2026-12-25)

- Commit `cfb5011ac930d120e50e7a6eea573fa1c2303f87` on branch `v2`. CI run `51882107013` is completed with conclusion success. All seven jobs passed, including `web` on `ubuntu-latest`.
- Partial comparison failure: `loadComparison()` in `ArticleLookup.tsx` keeps successful series when one title fails, and retries only the failed title. Test: "preserves successes on either side of a failed title and retries only that title" in `ArticleLookup.test.tsx`.
- Task 10.1: accepted on the Ubuntu CI web job and the local Windows verification, as the owner stated for this closure.
- Task 10.3: `web/src/pages/index.astro`, `web/src/pages/about.astro` and `web/public/_headers` are identical to `main`. The default CSP is restored to `connect-src 'self'`. Shared V1 files changed on `v2` (`Base.astro`, `Header.tsx`, `astro.config.mjs`, `sitemap.xml.ts`, and the type-only change in `echartsRenderer.ts` approved under OD-10-1) add only flag-gated output. Their flag-off equivalence is verified under Spec 11 (Property 23).
- Spec 10 is complete.

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1.1", "2.1", "3.1", "4.1"] },
    { "id": 1, "tasks": ["1.2", "2.2", "3.2", "4.2", "5.1", "6.1", "7.1", "8.1"] },
    { "id": 2, "tasks": ["1.3", "2.3", "4.3", "5.2", "6.2", "7.2", "8.2", "9.1"] },
    { "id": 3, "tasks": ["5.3", "6.3"] },
    { "id": 4, "tasks": ["10.1", "10.2", "10.3"] }
  ]
}
```
