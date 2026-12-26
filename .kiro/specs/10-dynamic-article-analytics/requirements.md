# Requirements Document

## Introduction

Spec 10 completes the V2 dynamic article analytics that a visitor uses after opening an article. The browser already searches English Wikipedia, resolves redirects, fetches per-article daily views for five ranges, caches responses for 24 hours, and shows a sparkline with a table. Those parts are on branch `v2` (`web/src/lib/lookup.ts`, `web/src/components/ArticleLookup.tsx`, `web/src/pages/article.astro`, from commits `3e154e5` and `29dea50`) and are not rebuilt here.

Spec 10 covers the remaining gaps:
1. Partial weekly and monthly buckets are labelled complete.
2. Errors are not separated by cause, so a missing article reads as a connection problem.
3. Pacing is one queue per host, not one budget across both hosts as Spec 07 requires.
4. Responses have no size cap (Spec 07 finding L2).
5. The article view shows a sparkline, not a chart with axes, although Spec 07 Requirement 7 asks for charts.
6. Articles cannot be compared.
7. Search returns one page of ten results with no way to see more.
8. The cache lives in page memory, so it is lost on reload.

Out of scope: the weekly leaderboard UI; watchlists and personal data; multilingual analytics; Wikidata event annotations; bot filtering beyond what Spec 07 allows; any live request in CI; any change to V1 routes, V1 data, or V1 workflows; the V2 cutover; and the Phase 3 snapshot restore reconciliation for `lake-20261225T045839Z-f85fba`.

The owner approved OD-10-1 to OD-10-6, recorded in `design.md`. Browser-direct lookups stay gated by Spec 07 V2-1: nothing in this spec enables them in production.

## Glossary

- **Article_Series**: the daily, weekly or monthly views for one resolved article over one range.
- **Bucket**: one weekly (Monday to Sunday, UTC) or monthly (calendar month, UTC) period in an Article_Series.
- **Partial_Bucket**: a Bucket that extends beyond the requested start or end date.
- **Shared_Limiter**: the single request queue that covers both Wikimedia hosts used by the browser.
- **Lookup_Error**: a classified failure with a kind, a message and a retry rule.
- **Article_Comparison**: up to three Article_Series aligned on one date axis.

## Requirements

### Requirement 1: Bucket completeness

**User Story:** As a visitor, I want weekly and monthly totals to show when a period is incomplete, so that a partial month is not read as a full month.

#### Acceptance Criteria

1. WHEN a Bucket extends beyond the requested start or end date, THE Article_Viewer SHALL mark it incomplete.
2. THE Article_Viewer SHALL NOT present a total for an incomplete Bucket as a complete value. It SHALL show the Bucket as a gap, with its observed and expected day counts.
3. THE Article_Viewer SHALL report, for each Bucket, the number of observed days and the number of days in its span within the requested range.
4. THE Article_Viewer SHALL keep Spec 07 Requirement 7.2: a day absent from the response is null, and a Bucket with any null day is incomplete.

### Requirement 2: Error classification

**User Story:** As a visitor, I want the message to say what went wrong, so that I know whether retrying can help.

#### Acceptance Criteria

1. THE Article_Viewer SHALL classify each failure as one of: `not_found` (title missing or invalid), `no_views` (no pageviews returned for the range), `rate_limited`, `unavailable` (other HTTP failure), `network` (transport failure or timeout), `invalid` (response fails its contract), or `too_large`.
2. WHEN the kind is `not_found`, THE Article_Viewer SHALL show no retry control and SHALL show a link to the article on Wikipedia.
3. WHEN the kind is `rate_limited`, `unavailable` or `network`, THE Article_Viewer SHALL show a retry control and SHALL keep the link to the article.
4. WHEN the kind is `no_views`, THE Article_Viewer SHALL say that no pageviews were returned for this range and SHALL offer a longer range.
5. IF the kind is `invalid` or `too_large`, THEN THE Article_Viewer SHALL show a message without retry and SHALL not display partial data.

### Requirement 3: Shared pacing

**User Story:** As the owner, I want the browser to respect one request budget across Wikimedia hosts, so that a visitor cannot exceed the pacing Spec 07 sets.

#### Acceptance Criteria

1. THE Shared_Limiter SHALL send requests to `en.wikipedia.org` and `wikimedia.org` through one queue, one at a time.
2. THE Shared_Limiter SHALL allow no more than 60 requests in any rolling 60-second window (OD-10-2).
3. WHEN a response is 429, THE Shared_Limiter SHALL pause the whole queue for at least 60 seconds or for the `Retry-After` value, whichever is longer.
4. WHEN a response is 503 with `Retry-After`, THE Shared_Limiter SHALL pause the whole queue for that value.
5. THE Shared_Limiter SHALL NOT retry a request on its own. A retry happens only after a visitor presses the retry control.

### Requirement 4: Response size limits and validation

**User Story:** As the maintainer, I want responses bounded before they are parsed, so that an unexpected payload cannot exhaust browser memory.

#### Acceptance Criteria

1. THE Article_Viewer SHALL reject a response whose `Content-Length` exceeds the cap for its endpoint before parsing it (OD-10-6).
2. WHEN a response has no `Content-Length`, THE Article_Viewer SHALL stop reading once the cap is passed and reject the response.
3. THE Article_Viewer SHALL validate every response against its contract (title, page ID, namespace, timestamps, non-negative integer views) and reject a failing response as `invalid`.

### Requirement 5: Article chart

**User Story:** As a visitor, I want a chart with axes for an article, so that I can read levels and dates, not only a shape.

#### Acceptance Criteria

1. THE Article_Viewer SHALL draw the Article_Series with axes, a date axis and a value axis starting at zero.
2. THE Article_Viewer SHALL draw a null day or incomplete Bucket as a gap.
3. THE Article_Viewer SHALL provide a table with the same values, the observed day count and the Bucket status, so the data is available without the chart.
4. THE chart SHALL load only after an article is opened, and SHALL NOT load on the search page alone.
5. THE chart and table SHALL pass the axe-core accessibility checks used in CI.

### Requirement 6: Article comparison

**User Story:** As a visitor, I want to compare up to three articles on one date axis, so that I can see their relative attention over the same days.

#### Acceptance Criteria

1. THE Article_Viewer SHALL accept up to three distinct article titles in the URL and encode them in the query string, so that a comparison can be shared (OD-10-4).
2. THE Article_Viewer SHALL align all series on the union of their dates. A date missing from a series is a gap for that series.
3. THE Article_Viewer SHALL offer absolute views and normalized values from 0 to 100, where each series is divided by its own peak in the range.
4. THE Article_Viewer SHALL show each article's own resolved title, and SHALL NOT combine former titles into a series.
5. THE V1 comparison route (`/compare/`) SHALL NOT change behavior.

### Requirement 7: Search results

**User Story:** As a visitor, I want to see more than the first ten search results, so that I can find the article I mean.

#### Acceptance Criteria

1. THE Article_Viewer SHALL request search results in pages of ten and offer a control to load the next page.
2. THE Article_Viewer SHALL remove duplicate titles across pages.
3. WHEN no further results exist, THE Article_Viewer SHALL hide the control and say that the list is complete.
4. THE Article_Viewer SHALL apply Requirement 2 to search failures.

### Requirement 8: Cache

**User Story:** As a visitor, I want a recent article to load without another request, even after I reload the page.

#### Acceptance Criteria

1. THE Article_Viewer SHALL reuse a response for the same resolved title, range and end date for 24 hours in that browser (OD-10-3).
2. THE Article_Viewer SHALL keep at most 20 cached Article_Series and remove the oldest first.
3. IF browser storage is unavailable, THEN THE Article_Viewer SHALL fall back to page memory and keep working.
4. THE cache SHALL hold only Wikimedia responses that passed Requirement 4. It SHALL NOT store personal data.

### Requirement 9: Identity and redirects

**User Story:** As a visitor, I want to know when the title I typed is a redirect, so that I understand which history I am looking at.

#### Acceptance Criteria

1. THE Article_Viewer SHALL key each Article_Series by the resolved title and show that title.
2. WHEN the requested title redirects, THE Article_Viewer SHALL say that redirect and former-title traffic is not included.
3. THE Article_Viewer SHALL keep Spec 07 Requirement 7.3 and SHALL NOT merge a renamed article's history with its former title.

### Requirement 10: Offline testing and isolation

**User Story:** As the owner, I want every new behavior tested without the network, and V1 left alone.

#### Acceptance Criteria

1. Every test in this spec SHALL use mocked `fetch`, fake timers or fixtures. CI SHALL make no live request.
2. THE V1 routes, V1 data, V1 workflows and the V1 dbt project SHALL NOT change. V1 component changes are allowed only if they are type-only and existing V1 tests pass (OD-10-1).
3. THE spec SHALL NOT add a dependency without a one-line purpose recorded in the task that adds it (OD-10-3).
4. THE V2 article routes SHALL keep the disclosure that a search or article view shares the query or title and the visitor's IP address with Wikimedia.
