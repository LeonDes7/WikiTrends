# Implementation Plan

## Overview

Spec 11 adds the V2 weekly pages to `web/` behind the build flag `WIKITRENDS_V2_UI`, with the flag off by default. Every task is offline: fixtures, mocked data, and no live request. The tasks follow owner decisions OD-11-1 to OD-11-7 in `design.md`, approved by the owner. No workflow file changes (Requirement 10).

## Tasks

- [x] 1. Flag and isolation
  - [x] 1.1 Add the build-time flag reader in `web/src/lib/weeklyFlag.ts`, and check that Astro frontmatter sees `WIKITRENDS_V2_UI` at build time (OD-11-1)
    - _Requirements: 1.1, 1.2_
  - [x] 1.2 Restore `web/src/pages/index.astro` and `about.astro` to their `main` content, and add the flagged V2 link to the header (OD-11-6)
    - _Requirements: 1.3, 7.1_
  - [x] 1.3 Write the flag-off equivalence test: build with the flag unset and compare every V1 page and data file with the `main` build
    - **Property 23: Flag-off equivalence**
    - **Validates: Requirements 1.1, 1.3**

- [x] 2. Data input and contract
  - [x] 2.1 Add the build step that copies `export/` from a named restored `v2lake-` snapshot, and fails if a file is missing (OD-11-2)
    - _Requirements: 2.1, 2.3_
  - [x] 2.2 Write the parsers for index, week, board and leader in `weeklyData.ts`, with unknown-field and range checks (OD-11-4)
    - _Requirements: 2.2, 2.4_
  - [x] 2.3 Write the parser and schema agreement property test with fixtures from the Spec 08 examples
    - **Property 24: Parser and schema agreement**
    - **Validates: Requirements 2.2, 2.3**

- [x] 3. Weekly homepage
  - [x] 3.1 Build `/weekly/` with the latest Published_Week, its dates, status, revision, publication time, completeness, universe statement and withheld list
    - _Requirements: 3.1, 3.3, 3.4_
  - [x] 3.2 Add `WeeklyTable.tsx` with the top 100 rows in stored order, the columns in Requirement 3.2, and paging to the full list (OD-11-3)
    - _Requirements: 3.2, 8.1, 8.4_

- [x] 4. Archive and week selection
  - [x] 4.1 Generate `/weekly/<monday>/` for each Published_Week, with its revision and an incomplete-week banner that lists missing dates
    - _Requirements: 4.1, 4.3, 4.4_
  - [x] 4.2 Add `WeekSelector.tsx` with previous and next links and a newest-first list of all published weeks (OD-11-5)
    - _Requirements: 4.2_
  - [x] 4.3 Write the table and selector fidelity property test
    - **Property 25: Table and selector fidelity**
    - **Validates: Requirements 3.2, 4.2**

- [x] 5. Article and comparison links
  - [x] 5.1 Link resolved rows to `/article/?titles=<canonical_title>`, and show unresolved rows without a link (OD-11-7)
    - _Requirements: 5.1_
  - [x] 5.2 Add the "Compare top 3" action with `range=30d`, and confirm that the V2 pages make no request on load
    - _Requirements: 5.2, 5.3_

- [x] 6. Methodology and freshness
  - [x] 6.1 Build `/weekly/methodology/` with every limit listed in Requirement 6.1
    - _Requirements: 6.1_
  - [x] 6.2 Add `Freshness.tsx` with the latest published week, git SHA, run identifier, publication time, and a notice for an incomplete latest week
    - _Requirements: 6.2, 6.3_

- [x] 7. Navigation
  - [x] 7.1 Add the flagged items "Weekly" and "Article lookup" to the header, with `aria-current="page"` and keyboard access
    - _Requirements: 7.1, 7.2_

- [x] 8. Accessibility and responsive layout
  - [x] 8.1 Check that each leaderboard table has a caption, scoped headers, a narrow layout below 640 pixels, and a scrollable region for the other columns
    - _Requirements: 8.1_
  - [x] 8.2 Add axe-core and keyboard tests for each V2 route at 390 and 1280 pixels
    - _Requirements: 8.2, 8.3_

- [x] 9. Offline tests and verification
  - [x] 9.1 Add synthetic fixtures under `web/e2e/fixtures/`, each labelled synthetic, and check that no production build includes them
    - _Requirements: 9.1_
  - [x] 9.2 Add Vitest tests for formatting, movement labels, selector and link builders, and Playwright tests for each V2 route
    - _Requirements: 9.2, 9.3_
  - [x] 9.3 Run Vitest, eslint, prettier, `astro check` and the build on Linux, and the flagged build locally on Windows, with no workflow change
    - _Requirements: 10.1_

## Verification scope

Windows verification covered both flag values, isolated synthetic fixtures and a byte comparison against `main` at `f2f50ce`. The existing Ubuntu web job covers the default build. Task 9.3 awaits that job on the implementation commit. The comparison and flagged browser tests run locally. No workflow changes.

### Closure (commit cfb5011, 2026-12-25)

- Flag: `weeklyEnabled()` in `web/src/lib/weeklyFlag.ts` is true only when `WIKITRENDS_V2_UI` is exactly `1`. The default is off.
- Flag-off equivalence, reproduced on 2026-12-25: a clean export of `main` (`f2f50ce`) and of `cfb5011`, each built with `pnpm build` and the flag unset. The repository's `web/e2e/equivalence.mjs` reported `Identical build: 44 files`. The file list and every file's bytes match.
- Loader and parsers: `readSnapshot()` in `weeklySnapshot.ts` checks the `v2lake-` name, rejects symlinks, and parses every file through the Spec 08 contracts. `weekly.test.tsx` has seven tests covering these checks.
- Pages: `/weekly/` shows the latest Published_Week, a top-100 table with Previous and Next page buttons, a "Compare top 3" link when three resolved titles exist, and the withheld list. `/weekly/<monday>/` adds the revision, the completeness line and the incomplete banner. `/weekly/methodology/` lists every limit in Requirement 6.1.
- Freshness: the panel shows the week's status, revision, publication time, run identifier and git SHA. An incomplete latest week appears as the status word "incomplete". This meets the requirement in its minimal form.
- Decisions: OD-11-1 to OD-11-7 are recorded as owner-approved in `design.md`.
- ECharts isolation: `WeeklyTable.tsx`, `WeekSelector.tsx`, `Freshness.tsx`, `Header.tsx`, `Base.astro` and `web/src/v2/weekly.astro` do not import ECharts. Only the `/article/` route loads `echartsRenderer`, lazily.
- Test coverage: Vitest runs in CI and passes. `web/e2e/weekly.spec.ts` covers keyboard navigation, axe-core for WCAG 2.2 AA on five routes, paging, the banner, and the compare link. The suite skips itself when no flagged build exists, and CI builds only the default site. So the Playwright suite does not run in CI. The owner accepted the earlier local runs. Adding a flagged CI job needs a workflow change, which is listed in Spec 12.
- Spec 11 is complete with the caveat above.

## Notes

- Spec 11 does not authorize production deployment. The V2 pages stay off the production project until Spec 12 is approved.
- Browser-direct lookups stay gated by V2-1. Nothing in this spec enables them.
- The Phase 3 snapshot restore reconciliation for `lake-20261225T045839Z-f85fba` still gates cutover.

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1.1", "2.1", "2.2"] },
    { "id": 1, "tasks": ["1.2", "2.3", "3.1", "4.1", "6.1", "7.1"] },
    { "id": 2, "tasks": ["1.3", "3.2", "4.2", "5.1", "6.2"] },
    { "id": 3, "tasks": ["4.3", "5.2", "8.1"] },
    { "id": 4, "tasks": ["8.2", "9.1", "9.2"] },
    { "id": 5, "tasks": ["9.3"] }
  ]
}
```
