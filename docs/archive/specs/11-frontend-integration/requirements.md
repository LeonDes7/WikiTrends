# Requirements Document

## Introduction

Spec 11 connects the V2 weekly data (Specs 08 and 09) and the V2 article analytics (Spec 10) to the public site. The browser code for article lookup, charts, comparison, search paging and the cache already exists on branch `v2` (`web/src/pages/article.astro`, `web/src/components/ArticleLookup.tsx`, `ArticleChart.tsx`, `web/src/lib/articleSeries.ts`, `articleCompare.ts`, `articleCache.ts`, `lookupTransport.ts`). Spec 11 reuses them and does not rebuild them.

Spec 11 adds what is still missing:
1. A build-time switch that keeps V2 pages out of the V1 build unless enabled.
2. A reader for the V2 weekly JSON, with types checked against `schemas/v2/`.
3. The weekly homepage, a week archive, and a week selector.
4. Links from ranked rows to the article route and to comparison.
5. A V2 methodology page and completeness and freshness displays.
6. Navigation, responsive layout and accessibility for the new pages.
7. Offline tests.

Out of scope: the V2 cutover and retirement of V1 pages (Spec 12, which needs owner approval and the Phase 3 gate); browser-direct lookup approval (Spec 07 V2-1); new weekly data or ranking logic; watchlists and accounts; multilingual analytics; breakout scores; Wikidata annotations; and any change to V1 data files, V1 workflows or the V1 dbt project.

The owner approved decisions OD-11-1 to OD-11-7 in `design.md`.

## Glossary

- **V2_UI_Flag**: the build-time setting `WIKITRENDS_V2_UI`. The V2 pages are built only when it is `1`.
- **Weekly_Export**: the JSON files of a restored `v2lake-` snapshot: `export/meta/weeks.json`, and `export/weeks/<monday>-r<revision>.json`.
- **Week_Page**: a page that shows one published Week.
- **Universe_Statement**: the text that says the leaderboard covers English Wikipedia articles in the daily top 1,000 lists.
- **Published_Week**: a Week listed in the index with status `complete` or `incomplete`.

## Requirements

### Requirement 1: Coexistence and isolation

**User Story:** As the owner, I want the V1 site unchanged while V2 pages are in development, so that visitors and V1 deployments are not affected.

#### Acceptance Criteria

1. WHEN V2_UI_Flag is not `1`, THE site build SHALL produce no V2 route, no V2 navigation item and no Weekly_Export file.
2. WHEN V2_UI_Flag is `1`, THE V2 routes SHALL be `/weekly/`, `/weekly/<monday>/` and `/weekly/methodology/`, and the existing `/article/` route SHALL keep its path.
3. THE V1 pages and V1 data files SHALL be identical to those on `main` when V2_UI_Flag is not `1` (OD-11-6).
4. THE V2 pages SHALL NOT be deployed to the production Pages project before the Spec 12 cutover is approved.

### Requirement 2: Weekly data input and contract

**User Story:** As the maintainer, I want the site to read the published weekly files and fail loudly when they do not match their contract.

#### Acceptance Criteria

1. THE site build SHALL read Weekly_Export from a restored `v2lake-` snapshot that is named by its snapshot identifier (OD-11-2). It SHALL NOT read live Wikimedia data.
2. THE build SHALL validate each index, week and board file against `schemas/v2/` before rendering it (OD-11-4).
3. IF a file fails validation or is missing, THEN THE build SHALL fail and SHALL NOT publish a partial Week_Page.
4. THE build SHALL NOT render a leaderboard with more than 1,000 rows or a week with more than 54 index entries.

### Requirement 3: Weekly homepage

**User Story:** As a visitor, I want to see the latest published week and its top articles at a glance.

#### Acceptance Criteria

1. `/weekly/` SHALL show the latest Published_Week with its window dates, status, revision, publication time, leaderboard count, observed dates and missing dates.
2. `/weekly/` SHALL show the top 100 rows of that week, in stored rank order, with rank, title, observed views, observed days, best daily rank, average daily rank, movement and streak.
3. `/weekly/` SHALL show the Universe_Statement and the limits in Requirement 6.1.
4. `/weekly/` SHALL list withheld Weeks as withheld, with no leaderboard and no ranks.

### Requirement 4: Archive and week selection

**User Story:** As a visitor, I want to look at an earlier week and move between weeks.

#### Acceptance Criteria

1. THE site SHALL generate one Week_Page for each Published_Week in the index, with its revision number.
2. Each Week_Page SHALL offer previous and next Published_Week links and a list of all published weeks, sorted newest first (OD-11-5).
3. WHEN a Published_Week has status `incomplete`, its page SHALL show a visible banner and list its missing dates.
4. WHEN a Published_Week has a revision above 1, its page SHALL say which revision is shown.

### Requirement 5: Article and comparison links

**User Story:** As a visitor, I want to open any ranked article and compare the top articles.

#### Acceptance Criteria

1. Each row with `resolution_status` `resolved` SHALL link to `/article/?titles=<canonical_title>`. A row with `unresolved` SHALL show the source title and a note, with no link (OD-11-7).
2. Each Week_Page SHALL offer a "Compare top 3" action that links to `/article/?titles=` with the three highest resolved canonical titles and `range=30d`.
3. THE V2 pages SHALL NOT make any Wikimedia request on load. Requests start only when a visitor opens the article route.

### Requirement 6: Methodology, freshness and completeness

**User Story:** As a reader, I want to know what the numbers mean and how complete they are.

#### Acceptance Criteria

1. `/weekly/methodology/` SHALL state these limits: observed views are a partial count per week; automated traffic may be included; missing is not zero; pageviews are not people or customers; language editions are not countries; redirects and renames affect series; weeks run Monday to Sunday in UTC; a week is complete only with all seven days, incomplete with five or six, and withheld with fewer; the minimum of 900 articles per day; streaks are lower bounds when history is short; and the site is not affiliated with the Wikimedia Foundation.
2. The site SHALL show freshness: latest published week, its git SHA, its run identifier and its publication time. WHEN the latest week is incomplete, the freshness panel SHALL say so.
3. Each Week_Page SHALL show a completeness line: observed days out of seven.

### Requirement 7: Navigation

**User Story:** As a visitor, I want to reach the V2 pages from the site header.

#### Acceptance Criteria

1. WHEN V2_UI_Flag is `1`, THE header SHALL show "Weekly" and "Article lookup" in addition to the existing items.
2. THE current page SHALL be marked with `aria-current="page"`, and every navigation item SHALL be reachable by keyboard.

### Requirement 8: Responsive layout and accessibility

**User Story:** As a visitor on any device, I want the leaderboard to read clearly and to work with a keyboard and a screen reader.

#### Acceptance Criteria

1. Each leaderboard SHALL be a semantic table with a caption and column headers with scope. Below 640 CSS pixels it SHALL show rank, title, observed views and movement, and keep the remaining columns in a horizontally scrollable region.
2. Each V2 route SHALL pass axe-core checks for WCAG 2.2 AA at 390 and 1280 pixels wide.
3. Each V2 route SHALL be fully usable with a keyboard, with a visible focus state.
4. Movement SHALL be shown as text with an arrow or label. Colour SHALL NOT be the only signal.

### Requirement 9: Offline testing

**User Story:** As the owner, I want every V2 page tested with synthetic data and no network.

#### Acceptance Criteria

1. Test fixtures SHALL be labelled synthetic, SHALL live under `web/tests/` or `web/e2e/`, and SHALL NOT be included in a production build.
2. Vitest tests SHALL cover parsing, formatting, movement labels, the week selector and the link builder. Playwright tests with fixture files SHALL cover each V2 route.
3. CI SHALL make no live request.

### Requirement 10: Workflows

**User Story:** As the owner, I want the workflow files unchanged in this spec.

#### Acceptance Criteria

1. THIS spec SHALL NOT add a workflow, a schedule, or a change to an existing workflow. Any CI change needs a separate owner decision.
