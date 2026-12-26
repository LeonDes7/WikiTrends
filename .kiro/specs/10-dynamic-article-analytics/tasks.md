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

- [ ] 10. Verification
  - [ ] 10.1 Run Vitest, eslint, prettier, `astro check` and the build in CI on Linux and Windows, with no live request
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
