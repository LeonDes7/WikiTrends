# Design Document

## Overview

Spec 10 extends the V2 article lookup on branch `v2`. The lookup client, the article page and the failure panel already exist. The work here fixes calculation and error handling, bounds the browser's request rate and response sizes, and adds the chart, comparison, search paging and persistent cache. New code goes in `web/src/lib/` and `web/src/components/`. V1 code is not changed, except for the type-only change approved under OD-10-1.

Labels: **[Built]** present on `v2` at `9635432`; **[Gap]** missing or wrong.

## Current state audit (commit 9635432, branch v2)

| Capability | Where | Status |
|---|---|---|
| Wikipedia search, titles only, 10 results | `lookup.ts` `search()` | [Built]. No paging (Gap, Req 7) |
| Redirect resolution and resolved title | `lookup.ts` `load()`, `pages` and `redirects` | [Built], tested in `lookup.test.ts` |
| Per-article daily views, five ranges, granularity | `lookup.ts` `load()`, `pointsFor()` | [Built] |
| Null days and gaps | `pointsFor()`, `buildSparklineSegments` | [Built] |
| Weekly and monthly sums | `pointsFor()` | [Built], but partial edge buckets are marked complete (Gap, Req 1) |
| Error messages | `ArticleLookup.tsx` `run()` | [Built], but `Article unavailable` is a plain Error, so it shows the connection message (Gap, Req 2) |
| 429 and 503 handling | `lookup.ts` `channel()` | [Built] |
| Pacing | `lookup.ts` `createLookupClient()`, two `channel()` calls | [Gap]: one queue per host, 1 request per second each, so up to 120 per minute across both hosts. Spec 07 design says 60 across both (Req 3) |
| Response size cap | none | [Gap], Spec 07 finding L2 (Req 4) |
| Response validation | `object()`, `pointsFor()` checks | [Built] for pageviews and search; no check of page ID type beyond `typeof` |
| Chart with axes | none on the V2 page. `ArticleLookup.tsx` draws an SVG sparkline and a table | [Gap] (Req 5). V1 ECharts renderer exists in `echartsRenderer.ts` |
| Comparison | none in V2. V1 `compare.ts` and `series.ts` use topic slugs and `TopicData` | [Gap] (Req 6) |
| Cache | `lookup.ts` `article()`, in-memory `Map`, 24 hours, 20 entries | [Built] for the page session. Lost on reload (Gap, Req 8) |
| Redirect notice | `ArticleLookup.tsx` | [Built] |
| Series helpers | `series.ts` `seriesSummary()` (generic over points) | [Built], reusable |
| Tests | `lookup.test.ts` (CSP and hosts, encoding, Retry-After, rate-limit retry, monthly gaps, weekly sums), `components.test.tsx`, `e2e/lookup.spec.ts` | [Built]. Missing: partial buckets, error kinds, shared pacing, size caps, comparison, paging, cache bounds |
| Browser-direct approval | Spec 07 V2-1 | Open. Nothing here enables production use |

Spec 07 Requirement 7 status: criteria 1, 2 (null days), 3 (redirect notice) are met. Criterion 4 is met for the retry control and the article link, but errors are not classified (Req 2). Criterion 5 is met for 24-hour reuse within the page session, but not across reloads (Req 8). Criterion 6 stays with V2-1.

## Approved owner decisions

The owner approved option A for all six decisions before implementation.

- OD-10-1 reuses the lazy ECharts renderer with only a type change in shared code.
- OD-10-2 sets one rolling 60-request-per-minute queue across both hosts.
- OD-10-3 uses native IndexedDB with a 24-hour lifetime, 20 entries and memory fallback.
- OD-10-4 keeps shareable comparisons on the article route using the titles parameter.
- OD-10-5 pages search results ten at a time.
- OD-10-6 caps pageviews at 1 MB and search at 256 KB before JSON parsing.

| ID | Decision | Options | Recommendation and reason |
|---|---|---|---|
| OD-10-1 | Chart library for article series, and V1 touch | A: lazy ECharts through `echartsRenderer.ts`, with a type-only change so it accepts `{label, slug}` instead of `TopicData`. B: new small renderer in V2 code. C: keep the SVG sparkline | **A.** Req 5 needs axes. The renderer is already tree-shaken and tested. The type change does not change V1 behavior. V1 tests must pass. Option B duplicates about 100 lines. Option C fails Req 5 |
| OD-10-2 | Pacing budget | A: one queue, 60 requests per rolling minute across both hosts. B: keep one queue per host (about 120 per minute combined) | **A.** Matches the Spec 07 design. Visitor traffic is small, so the cost is low |
| OD-10-3 | Persistent cache and dependencies | A: native IndexedDB, no new dependency, 24-hour TTL, 20 entries. B: add `idb-keyval` (new dependency, owner approval with a one-line purpose). C: keep page memory | **A.** No new dependency is needed. The data stays in the visitor's browser. Option C fails Req 8.1 across reloads |
| OD-10-4 | Where comparison lives | A: article route with a `titles` query parameter, up to three. B: reuse V1 `/compare/` | **A.** V2 titles are not topic slugs, and V1 `/compare/` must not change |
| OD-10-5 | Search paging | A: pages of ten with a load-more control (`sroffset`). B: keep ten | **A.** Req 7 asks for more results. The control adds one request per page |
| OD-10-6 | Response size caps | A: 1 MB for pageviews, 256 KB for search. B: other values | **A.** Basis: `DATA_SOURCES.md` records 641,531 bytes for a 4,194-row full history. A 3-year daily response has 1,096 rows, so it is estimated near 170 KB. [Est] The owner approved these values |

V2-1 (browser-direct lookups) stays open and is not decided here.

## Architecture

```mermaid
flowchart LR
  U[Visitor] --> F[Search or article]
  F --> L[Shared_Limiter, 60 per minute]
  L --> W[en.wikipedia.org action API]
  L --> M[wikimedia.org per-article API]
  W --> V[validate, size cap]
  M --> V
  V --> B[bucket calculation, completeness]
  B --> C[(IndexedDB cache, 24 h, 20 entries)]
  B --> R[Article_Series]
  R --> G[chart island, lazy]
  R --> T[table]
  R --> X[comparison alignment]
```

## Components and Interfaces

| Module | Responsibility | Change |
|---|---|---|
| `web/src/lib/lookup.ts` | Search, resolve, fetch, classify errors, pacing, size caps | Extended. One `Shared_Limiter` replaces the two channels. A `LookupFailure` with a kind replaces the status-only error. The response size check runs before parsing |
| `web/src/lib/articleSeries.ts` (new) | Bucket calculation with completeness and day counts; conversion to chart points with gaps | New. Calls `seriesSummary()` from `series.ts` |
| `web/src/lib/articleCompare.ts` (new) | Parse and serialize up to three `titles`; align series on the union of dates; absolute and normalized values | New. Same rules as `alignComparison()` in `series.ts`, but for article series. No change to V1 `compare.ts` |
| `web/src/lib/articleCache.ts` (new) | IndexedDB store with TTL and bound, falling back to memory | New, native IndexedDB (OD-10-3) |
| `web/src/components/ArticleChart.tsx` (new) | Lazy React island that draws the series with the renderer adapter | New. Loads the renderer only after an article is opened (Req 5.4) |
| `web/src/components/ArticleLookup.tsx` | Search paging, failure kinds, chart and table, comparison controls | Extended |
| `web/src/components/echartsRenderer.ts` | Shared renderer | Type-only change approved under OD-10-1 |

Interfaces:

- `lookup.search(text, offset)` returns `{titles, nextOffset | null}`.
- `lookup.article(input, range, endDate)` returns `Article_Series`, or throws `LookupFailure`.
- `compare.parse(query)` returns `{titles, range, grain, mode}` with at most three distinct titles.

## Data Models

```ts
type Point = {
  date: string;          // bucket start, UTC
  views: number | null;  // null when incomplete
  complete: boolean;
  partial: boolean;      // span extends beyond the requested range
  observedDays: number;
  expectedDays: number;  // days of the span inside the requested range
};

type FailureKind =
  | "not_found" | "no_views" | "rate_limited" | "unavailable"
  | "network" | "invalid" | "too_large";

class LookupFailure extends Error {
  constructor(readonly kind: FailureKind, readonly status: number | null) { super(kind); }
}
```

`Article_Series` keeps the Spec 07 fields: `requested`, `title`, `pageId`, `redirected`, `granularity`, `start`, `end`, `points`, `fetchedAt`, `agent: "user"`, `access: "all-access"`.

## Calculation rules

Requirement 1 uses these rules:

1. A Bucket's span is its full set of UTC days. A week is Monday to Sunday. A month is the first to the last calendar day.
2. `expectedDays` is the count of span days inside `[start, end]`.
3. `partial` is true when the span extends beyond `start` or `end`.
4. `complete` is true only when `partial` is false and every span day has a value.
5. `views` is the sum of its days only when `complete` is true. Otherwise it is null.
6. The first and last Buckets of a range are the usual edge cases. Under these rules, a Bucket that starts before `start` or ends after `end` is always partial.

## Error Handling

| Condition | Kind | Retry control | Link to article |
|---|---|---|---|
| Title missing or invalid in the action API | `not_found` | No | Yes |
| Per-article metrics 404 | `no_views` | No. Offer a longer range | Yes |
| 429, or 503 with `Retry-After` | `rate_limited` | Yes, after the cooldown | Yes |
| Other 4xx or 5xx | `unavailable` | Yes | Yes |
| Transport error or timeout | `network` | Yes | Yes |
| Contract violation | `invalid` | No | Yes |
| Body over the cap | `too_large` | No | Yes |

The cooldown is the same rule as the current `channel()`: a 429 pauses for at least 60 seconds, and a `Retry-After` value sets the pause when it is longer.

## Correctness Properties

### Property 17: Bucket completeness
For any range, end date and daily values, a Bucket is complete only if its span lies inside the range and every span day has a value. A complete Bucket's views equal the sum of its days.
**Validates: Requirements 1.1, 1.2, 1.4**

### Property 18: Error classification
For each input in the table above, exactly one kind is produced. Retry is offered for `rate_limited`, `unavailable` and `network` only.
**Validates: Requirements 2.1, 2.3**

### Property 19: Shared pacing
For any schedule of requests to both hosts, no rolling 60-second window contains more than 60 requests, and a 429 pauses every queued request.
**Validates: Requirements 3.2, 3.3**

### Property 20: Size bound
A response with a `Content-Length` above the cap, or a stream above the cap, is never parsed.
**Validates: Requirements 4.1, 4.2**

### Property 21: Comparison alignment
For any set of up to three series, the aligned dates are the union of their dates. Each value equals the series' own value or null. Normalized values lie in 0 to 100, and the peak of each series with a positive peak equals 100.
**Validates: Requirements 6.2, 6.3**

### Property 22: Cache bounds
The cache never holds more than 20 entries, and it never returns an entry older than 24 hours.
**Validates: Requirements 8.1, 8.2**

The property tests use Vitest with seeded generated inputs and do not add a dependency. Each property runs at least 100 cases.

## Testing Strategy

- Unit and property tests with Vitest. Mocked `fetch`, fake timers and fixtures only.
- Component tests for the failure panel, paging control, chart fallback and comparison controls.
- Playwright tests with mocked routes. The article page is checked with axe-core, as Spec 07 requires.
- No live request in CI. The live check from Spec 07 V2-1 stays a manual step.

## Risks

| Risk | Mitigation |
|---|---|
| Shared pacing slows a visitor who opens many articles | 60 per minute is enough for normal use. The message names the cooldown |
| IndexedDB unavailable in some browsers | Memory fallback (Req 8.3) |
| The V1 type change breaks V1 charts | Existing V1 tests must pass. If they fail, use OD-10-1 option B |
| Size caps reject valid large responses | Caps are configurable constants. OD-10-6 is approved |
| Partial-bucket rule changes the weekly and monthly numbers users saw | The article chart explains gaps and the table reports status and observed days |

## Decision status

| ID | Decision | Status |
|---|---|---|
| V2-1 | Browser-direct lookups and privacy disclosure | Open. Gate for production use. Not decided here |
| OD-10-1 to OD-10-6 | As listed above | Approved, option A for each |
| Phase 3 | Snapshot reconciliation for `lake-20261225T045839Z-f85fba` | Open. Blocks cutover. |

## Implementation notes

- The article URL encodes up to three distinct titles as a pipe-separated `titles` parameter. A pipe is invalid in a Wikipedia title, so commas and ampersands in titles round-trip. The range selects daily, weekly or monthly points. The scale uses `mode=absolute` or `mode=normalized`.
- For example, `/article/?titles=Alpha%7CBeta&range=1y&mode=normalized` compares two titles by week. Each series uses its own positive peak. A zero-only series has no normalized values.
- The browser client serializes requests across both hosts, spacing starts at least one second apart. Response limits are 1,048,576 bytes for metrics and 262,144 bytes for both Action API operations. The stream limit applies even when a server supplies a length.
- Native IndexedDB stores at most 20 validated series in insertion order. Redirect aliases point to the resolved series and do not extend its expiry. Search results and failed lookups are never persisted.
- The shared renderer emits identical JavaScript to the Spec 09 base. Only the required topic fields in its TypeScript interface changed. The article chart imports the renderer when it has plottable data.
