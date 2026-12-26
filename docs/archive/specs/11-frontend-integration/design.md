# Design Document

## Overview

Spec 11 makes V2 weekly data and the V2 article tools visible on the public site, without changing what V1 visitors see. It uses a build-time flag, `WIKITRENDS_V2_UI`. The flag is off by default. With it off, the build produces the V1 site and nothing else. With it on, the build adds the V2 routes and the flagged navigation items.

Labels: **[Built]** present on `v2` at `c2da229`; **[Gap]** missing.

## Current state audit (commit c2da229, branch v2)

| Capability | Where | Status |
|---|---|---|
| Site layout, global CSS, tokens | `web/src/layouts/Base.astro`, `styles/global.css` | [Built]. Reused. `Base` already takes `title` and `description` |
| Article lookup, chart, comparison, cache, search paging | `article.astro`, `ArticleLookup.tsx`, `ArticleChart.tsx`, `articleSeries.ts`, `articleCompare.ts`, `articleCache.ts` | [Built] in Spec 10. Reused as link targets |
| Header navigation | `components/Header.tsx` | [Built] for V1: topic search over `/data/v1/index.json`, and a menu. No V2 items (Gap, Req 7) |
| Data loading | `lib/data.ts` | [Built] for `/data/v1/` only, fetched at run time. No Weekly_Export path (Gap, Req 2) |
| V2 types and parsers | none. `lib/contracts.ts` holds hand-written V1 interfaces and parsers | [Gap] (Req 2.2). `contracts.ts` says its types are derived from `schemas/`, but there is no generator |
| Freshness panel | `DataStatus.tsx` reads `/data/v1/meta/freshness.json` | [Gap] for V2 (Req 6.2) |
| Ranking table | `RankingTable.tsx` takes `IndexData` (V1 topics) | [Gap]. Not reusable for weekly rows |
| Methodology page | `pages/methodology.astro` has V1 text only. The V2 section is in `METHODOLOGY.md`, a repository file that the site does not render | [Gap] (Req 6.1) |
| About page | `pages/about.astro` has a V2 sentence on the `v2` branch from `29dea50`, which differs from `main` | [Gap] for Req 1.3. Must be reverted or flagged (OD-11-6) |
| Homepage | `pages/index.astro` has a link to `/article/` on the `v2` branch from `29dea50`, which differs from `main` | [Gap] for Req 1.3. Same fix |
| Sitemap | `pages/sitemap.xml.ts` lists V1 routes | [Gap] for V2 routes (flag on) |
| Feature flag | none in `web/` | [Gap]. Needed for Req 1 |
| Weekly JSON schemas | `schemas/v2/index`, `week`, `board`, `leaderboard` schema files, fingerprinted in `test_weekly.py` | [Built] in Spec 08. Used as the contract |
| Weekly JSON in the site | none. Publication writes to a `v2lake-` snapshot | [Gap]. No build step reads it (Req 2.1) |
| Tests | Vitest and Playwright in `web/`; `e2e/articleAnalytics.spec.ts` | [Built]. Need fixtures for V2 routes |

## Owner decisions

| ID | Decision | Options | Recommendation and reason |
|---|---|---|---|
| OD-11-1 | How V2 routes coexist with V1 | A: build-time flag `WIKITRENDS_V2_UI`, off by default, routes generated only when on. B: a separate preview project | **A.** One code path, and the default build is the V1 site. The preview at `wikitrends-v2-preview.hingzhang47.workers.dev` (Spec 07) can serve the flagged build for review without touching the production project |
| OD-11-2 | Where the site reads weekly data | A: build-time copy of `export/` from a restored `v2lake-` snapshot, named by its identifier. B: fetch from a public path at run time | **A.** Matches the static-first design. The build reads only files that passed the gate. B would need a new public path and a runtime contract |
| OD-11-3 | Rows shown on `/weekly/` | A: top 100 with a link to the full list, paged in steps of 100 to 1,000. B: all 1,000 rows in one virtualised table | **A.** No new dependency. B would add a virtualisation library, which needs owner approval |
| OD-11-4 | Type source for weekly data | A: generate TypeScript types from `schemas/v2` with a generator (new dev dependency, owner approval with a purpose). B: hand-written parsers plus a test that checks every parser against fixtures produced from the schemas | **B** for this spec, because it adds no dependency. The conventions prefer generated types. V1 `contracts.ts` also needs the same fix, which is a separate decision |
| OD-11-5 | Archive depth | A: all published weeks, up to 54, in one list. B: the latest 12 in the list, the rest by URL | **A.** The index already caps the list at 54 entries |
| OD-11-6 | V1 edits on `v2` (`index.astro`, `about.astro`) | A: revert both files to `main`, and put the V2 link in the flagged header. B: keep the edits behind the flag | **A.** Keeps V1 files identical to `main` (Req 1.3). The link is added by the header under the flag |
| OD-11-7 | Unresolved rows in the leaderboard | A: show the source title, a note, and no link. B: link to the article route with the source title | **A.** The source title may not be the article the visitor expects. A link could send them to the wrong page |

V2-1 (browser-direct lookups) and the Spec 12 cutover are gates outside this spec. Nothing here enables them.

## Architecture

```mermaid
flowchart LR
  S[(restored v2lake- snapshot)] -->|build step, OD-11-2| D[Read export index and referenced boards]
  D --> V[schema-checked parsers]
  V --> J[dist/data/v2 static JSON]
  V --> P1[/weekly/]
  V --> P2[/weekly/monday/]
  V --> P3[/weekly/methodology/]
  P1 & P2 --> A[/article/?titles=... Spec 10]
  F{WIKITRENDS_V2_UI=1} -.gates.-> P1 & P2 & P3 & H[header items]
```

The copy step runs only when the flag is `1`. The static endpoint copies the validated JSON bytes directly into `dist/data/v2/`. This keeps `public/` clean between builds and excludes unrelated snapshot contents. Test fixtures live in `web/e2e/fixtures/` and are labelled synthetic.

### Local builds

From `web/`, leave `WIKITRENDS_V2_UI` unset for V1. For an isolated preview, set it to `1` and set `WIKITRENDS_V2_SNAPSHOT` to the directory ending in the restored `v2lake-YYYYMMDDTHHMMSSZ-xxxxxx` identifier, directly above `export/`. Run `corepack pnpm build`. Only the index and the revision files it references are copied. A missing or invalid file fails the build.

For synthetic local testing in PowerShell, use the following commands. The generator creates an isolated temporary directory. Keep the default localhost site URL. The reserved synthetic identifier is rejected for non-local builds.

```powershell
$env:WIKITRENDS_V2_UI = "1"
$env:WIKITRENDS_V2_SNAPSHOT = node e2e/fixtures/weekly.ts
corepack pnpm build
corepack pnpm test:e2e e2e/weekly.spec.ts e2e/lookup.spec.ts e2e/articleAnalytics.spec.ts
```

## Routes

| Path | Built when flag is `1` | Content |
|---|---|---|
| `/weekly/` | yes | Latest Published_Week, top 100, universe statement, withheld list, links to archive and methodology |
| `/weekly/<monday>/` | yes, one per Published_Week | One week, revision, completeness, banner, selector, top 100, compare action |
| `/weekly/methodology/` | yes | Limits in Requirement 6.1, freshness panel, link to the data files |
| `/article/` | yes (already in Spec 10) | Article lookup. Unchanged |

Astro generates the `/weekly/<monday>/` paths from the index. When the flag is off, the Astro integration skips route registration. Tailwind also excludes V2 sources so the V1 stylesheet hash is stable.

## Components and Interfaces

| Module | Responsibility | Change |
|---|---|---|
| `web/src/lib/weeklyFlag.ts` (new) | Reads the flag in Astro config and exposes a compile-time boolean to the header and sitemap | New |
| `web/src/lib/weeklyData.ts` (new) | Parsers for index, week, board and leader, with schema checks (OD-11-4) | New |
| `web/src/lib/weeklyFormat.ts` (new) | Movement labels with arrows, completeness text, dates, numbers | New |
| `web/src/lib/weeklySelect.ts` (new) | Previous and next Published_Week, and the newest-first list | New |
| `web/src/lib/weeklyLinks.ts` (new) | Builds article and compare links from canonical titles | New |
| `web/src/components/WeeklyTable.tsx` (new) | Semantic leaderboard table with a caption, scoped headers and a narrow layout | New. Does not use `RankingTable` |
| `web/src/components/WeekSelector.tsx` (new) | Previous, next and list navigation | New |
| `web/src/components/Freshness.tsx` (new) | Freshness and completeness panel for V2 | New. Does not use `DataStatus` |
| `web/src/components/Header.tsx` | Adds the flagged items | Extended |
| `web/src/v2/weekly.astro` (injected rest route), `article.astro` (moved) | Route pages | New |
| `web/src/pages/index.astro`, `about.astro` | Restored to `main` | Changed back (OD-11-6) |
| `web/src/pages/sitemap.xml.ts` | Adds V2 routes when the flag is `1` | Extended |

## Data Models

The parsers mirror the Spec 08 schemas:

- `Index`: `window_start`, `window_end`, `latest_week`, `withheld_weeks[]`, `weeks[]` (each with `week_start`, `revision`, `status`, `file`).
- `Week`: `week_start`, `week_end`, `status`, `observed_dates[]`, `missing_dates[]`, `delayed_dates[]`, `published_at`, `revision`, `leaderboard_count`, `run_id`, `git_sha`, `left_censored`.
- `Leader`: `article_id`, `page_id`, `canonical_title`, `resolution_status`, `rank`, `observed_views`, `observed_days`, `best_daily_rank`, `avg_daily_rank`, `previous_rank`, `rank_delta`, `movement`, `streak_weeks`, `streak_censored`, `flags[]`.
- `Board`: `week`, `records[]` (Leader rows, at most 1,000).

Unknown fields are rejected, following the Spec 08 `extra forbid` setting.

## Error Handling

| Condition | Behaviour |
|---|---|
| Flag not `1` | No V2 route or data is produced. V1 build unchanged |
| Index or week file missing | Build fails. Nothing is published for the Week (Req 2.3) |
| File fails schema check | Build fails and names the file |
| Index lists a week with no file | Build fails |
| Browser fetch for an article fails | The article route shows its own failure panel (Spec 10) |
| Latest Week is incomplete | Freshness panel says so. The page still renders |

## Correctness Properties

### Property 23: Flag-off equivalence
For a build with the flag unset, every V1 page and data file is byte-identical to the build from `main`, and no output path starts with `/weekly/`.
**Validates: Requirements 1.1, 1.3**

### Property 24: Parser and schema agreement
For each fixture produced from a schema-valid Spec 08 example, the parser accepts it and returns the same values. For each fixture with an unknown field, a missing required field, or a value outside the schema's range, the parser rejects it.
**Validates: Requirements 2.2, 2.3**

### Property 25: Table and selector fidelity
The leaderboard shows exactly the stored rows in stored rank order, and its top 100 is the prefix of those rows. Previous and next links walk the published weeks in order, without skipping or repeating a week and without linking to a withheld week.
**Validates: Requirements 3.2, 4.2**

## Testing Strategy

- Vitest: parsers (Property 24, with deterministic size and coverage variants), formatting, movement labels, selector and link builders (Property 25).
- Build test: a flag-off build is compared with the `main` build (Property 23). Run locally with `node e2e/equivalence.mjs <reference-dist>` after building both trees with matching inputs and checkout settings. The existing CI workflow runs the default build.
- Playwright: fixture export for each V2 route, the header items, keyboard navigation, and the banner for an incomplete week. Fixtures are labelled synthetic.
- axe-core: each V2 route at 390 and 1280 pixels (Requirement 8.2).
- No live request. The copy step reads only a local directory in tests.

## Risks

| Risk | Mitigation |
|---|---|
| Build depends on a restored snapshot | The build fails with a clear message. The snapshot identifier is set in the build command (OD-11-2) |
| The V1 edits reverted on `v2` lose the V2 link | The link moves into the header under the flag |
| Hand-written parsers drift from the schemas | Property 24 uses fixtures from the Spec 08 examples. A schema change fails the test |
| Leaderboard rendering is slow on mobile | Top 100 by default. Paging for the rest |
| Movement colour alone hides meaning | Text and arrows are required (Req 8.4) |

## Owner decisions and remaining gates

| ID | Decision | Recommendation | Status |
|---|---|---|---|
| OD-11-1 | Coexistence by flag | A | Owner approved |
| OD-11-2 | Build-time data from a restored snapshot | A | Owner approved |
| OD-11-3 | Top 100 with paging, no new dependency | A | Owner approved |
| OD-11-4 | Hand-written parsers checked against fixtures | B | Owner approved |
| OD-11-5 | All published weeks in the archive list | A | Owner approved |
| OD-11-6 | Revert V1 edits on `v2` | A | Owner approved. The owner asked to keep V1 untouched |
| OD-11-7 | No link for unresolved rows | A | Owner approved |
| V2-1 | Browser-direct lookups | Open | Gate for production use. Not decided here |
| Cutover | Spec 12 and the Phase 3 snapshot reconciliation for `lake-20261225T045839Z-f85fba` | Open | Gate for cutover |
