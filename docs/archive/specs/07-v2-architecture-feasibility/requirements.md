# Requirements Document

## Introduction

Spec 07 audits WikiTrends V1, establishes whether V2 is feasible at $0/month, and fixes the V2
ranking methodology, data contracts and migration plan. It produces documents only. V2 replaces
"daily statistics for a fixed topic list" with "weekly discovery of the most viewed English
Wikipedia articles" and fetches individual article history on demand.

Evidence, measurements and the audit ledger are in [design.md](design.md). Audit date:
2026-12-25 at commit `2fcf81b`, reconciled the same day at `f2f50ce`.

## Glossary

- **V1**: the current production system (topic-based daily pipeline and site).
- **V2_System**: the weekly discovery pipeline and site defined by this spec.
- **Top_Source**: the Wikimedia endpoint `metrics/pageviews/top/en.wikipedia/all-access/{Y}/{m}/{d}`.
- **Week**: Monday to Sunday, UTC, identified by its Monday date.
- **Collector**: the V2 component that requests the Top_Source.
- **Ranker**: the V2 component that builds a Weekly_Leaderboard.
- **Weekly_Leaderboard**: at most 1,000 ranked articles for one Week.
- **Observed_Views**: the sum of an article's Top_Source views over the days it appears.
- **Published_Week**: a Weekly_Leaderboard that passed validation and was released.
- **History_Window**: the newest 54 Published_Weeks.
- **Article_Viewer**: the browser component that loads one article's series on demand.
- **Release_Process**: the V2 build, preview, cutover and rollback procedure.
- **Audit_Ledger**: the table in design.md of verified facts, unverified claims and missing access.

## Requirements

### Requirement 1: Repository audit

**User Story:** As the architect, I want verified facts separated from claims, so that decisions
rest on evidence.

#### Acceptance Criteria

1. THE Audit_Ledger SHALL label every finding as verified by file contents, verified by live observation, or unverified.
2. THE Audit_Ledger SHALL name each file or access needed to resolve every unverified item.
3. IF the repository contradicts a stated project assumption, THEN THE Audit_Ledger SHALL record the contradiction and the evidence.

### Requirement 2: Weekly collection

**User Story:** As the maintainer, I want polite, resumable collection, so that weekly discovery
runs unattended.

#### Acceptance Criteria

1. THE Collector SHALL send a compliant User-Agent, one request at a time, at no more than 60 requests per minute.
2. WHEN the Top_Source returns 429 or 503, THE Collector SHALL wait for `Retry-After` (at least 5 seconds) and slow all following requests.
3. IF a day returns 404, 5xx or a malformed payload after the allowed attempts, THEN THE Collector SHALL record the day as missing and write no values for it.
4. WHEN a later run finds a missing day of an unfinalized Week available, THE Collector SHALL store it.
5. WHEN the same day is collected twice, THE Collector SHALL keep one copy, chosen by the latest successful request.
6. WHEN a Week is collected with no failed requests, THE Collector SHALL send at most 7 requests to the Top_Source, a cap that does not count Action API title resolution or retries, which have their own budgets in design.md.

### Requirement 3: Week completeness and publication

**User Story:** As a visitor, I want to know how complete a week is, so that I can judge it.

#### Acceptance Criteria

1. WHEN all 7 days of a Week are stored and every stored day has at least 900 source articles (owner-approved threshold, 2026-12-25), THE Ranker SHALL publish the Week with status `complete`. A complete Week with a day below 900 SHALL NOT be published (Spec 08 gate, exit code 4).
2. IF 5 or 6 days are stored 72 hours after the Week ends, THEN THE Ranker SHALL publish the Week with status `incomplete` and list the missing dates.
3. IF fewer than 5 days are stored, THEN THE Ranker SHALL withhold the Week and keep the previous publication live.
4. WHEN a Week is published, THE V2_System SHALL treat its records as immutable unless a maintainer requests a recorded revision.

### Requirement 4: Ranking methodology

**User Story:** As a visitor, I want a transparent ranking, so that I can reproduce it.

#### Acceptance Criteria

1. THE Ranker SHALL exclude `Main_Page`, `-`, non-article namespaces and titles listed in the versioned exclusion file.
2. THE Ranker SHALL order articles by Observed_Views descending, then observed days descending, best daily rank ascending, average daily rank ascending, and article identifier ascending by code point.
3. THE Ranker SHALL assign consecutive unique ranks from 1 and keep at most 1,000 articles per Week.
4. THE Ranker SHALL report `observed_days`, `best_daily_rank` and `avg_daily_rank` using the source ranks as published.
5. THE Ranker SHALL NOT add values for days on which an article is absent from the Top_Source.
6. WHEN the Ranker runs twice on the same stored inputs, THE Ranker SHALL produce identical record content.

### Requirement 5: Movement badges and streaks

**User Story:** As a visitor, I want honest movement badges, so that "new" is not overstated.

#### Acceptance Criteria

1. WHEN an article is in the current and previous Week, THE Ranker SHALL set `movement` to `rising`, `falling` or `steady` from `rank_delta = previous_rank - rank`.
2. WHEN an article is absent from the previous Week and present in an earlier retained Week, THE Ranker SHALL set `movement` to `returning`.
3. WHEN an article is absent from every retained earlier Week and at least 4 earlier Weeks exist, THE Ranker SHALL set `movement` to `new`, meaning new within retained history.
4. IF fewer than 4 earlier Weeks exist, THEN THE Ranker SHALL set `movement` to `unknown`.
5. IF the immediately previous calendar Week is not published, THEN THE Ranker SHALL set `previous_rank` and `rank_delta` to null and flag `previous_week_unavailable`.
6. THE Ranker SHALL count `streak_weeks` as consecutive Published_Weeks ending with the current one.
7. IF a streak reaches the oldest retained Week or an unpublished Week, THEN THE Ranker SHALL set `streak_censored` to true.
8. THE V2_System SHALL display that the leaderboard is non-exhaustive: it counts only days on which an article was in Wikimedia's daily top 1,000.
9. WHILE a displayed Week is `incomplete`, THE V2_System SHALL show its missing dates next to the ranking.

### Requirement 6: Identity and contracts

**User Story:** As a developer, I want versioned contracts, so that pipeline and site agree.

#### Acceptance Criteria

1. THE V2_System SHALL validate every published file against a versioned schema for the leaderboard record and the week metadata defined in design.md.
2. WHEN a title can be resolved through the Action API, THE Ranker SHALL store the resolved title and page ID with the Week and use the page ID to match the article across Weeks.
3. IF a title cannot be resolved, THEN THE Ranker SHALL match it by title and flag `unresolved`.
4. THE V2_System SHALL keep leaderboard Observed_Views and per-article series values in separate, differently named fields.

### Requirement 7: On-demand article series

**User Story:** As a visitor, I want charts for any listed article, so that I can see its history
without the site tracking every article.

#### Acceptance Criteria

1. THE Article_Viewer SHALL offer 7-day, 30-day, 90-day, 1-year and 3-year ranges of `agent=user`, `all-access` views.
2. THE Article_Viewer SHALL represent a date absent from the response as null and draw it as a gap.
3. WHEN a requested title is a redirect, THE Article_Viewer SHALL show the resolved title and state that redirect and former-title traffic is not included.
4. IF a request is blocked, rate limited or fails, THEN THE Article_Viewer SHALL show an error with a retry control and a link to the article, and keep the leaderboard usable.
5. THE Article_Viewer SHALL send requests only after a visitor opens an article and SHALL reuse responses for the same article and range for at least 1 hour in that browser.
6. WHERE browser-direct access fails verification, THE V2_System SHALL adopt a cached proxy only after owner approval.

### Requirement 8: Storage and retention

**User Story:** As the maintainer, I want bounded storage, so that the free tier is never outgrown.

#### Acceptance Criteria

1. THE V2_System SHALL publish at most 54 Weeks and at most 54,000 leaderboard records.
2. THE V2_System SHALL retain raw and cleaned daily observations for the newest 62 Weeks.
3. THE V2_System SHALL retain at least the 4 newest valid V2 snapshots and prune older ones by the policy in design.md.
4. THE V2_System SHALL store V2 snapshots under a tag prefix that V1 does not read or prune.
5. IF a snapshot upload or restore fails verification, THEN THE V2_System SHALL keep the previous valid snapshot and publication.

### Requirement 9: Cost and limits

**User Story:** As the owner, I want sourced limit projections, so that V2 stays at $0.

#### Acceptance Criteria

1. THE design SHALL give a projected use and a limit for GitHub Actions, GitHub Releases, Cloudflare Pages and Wikimedia APIs.
2. THE design SHALL mark each figure as measured, documented, estimated or pending check.
3. IF any step requires payment or billing information, THEN THE Release_Process SHALL stop for owner approval.

### Requirement 10: Migration and rollback

**User Story:** As the owner, I want V1 untouched until V2 is proven, so that visitors see no
outage.

#### Acceptance Criteria

1. WHILE V2 is in development, THE Release_Process SHALL leave the V1 production branch, workflows, schedule, snapshots and Pages project unchanged by V2 work.
2. THE Release_Process SHALL verify V2 on a separate preview deployment against recorded acceptance checks before cutover.
3. IF cutover verification fails, THEN THE Release_Process SHALL restore the previous V1 deployment and schedule without deleting data.
4. WHEN V2 has passed post-cutover verification for 4 consecutive weekly runs and the owner approves, THE Release_Process SHALL retire V1 workflows while keeping Git history, the `v1.0.0` tag and the archived V1 specs.
5. THE Release_Process SHALL NOT delete V1 snapshots or operational data before the owner gives explicit post-cutover authorization for that deletion.
6. WHILE V1 operational snapshots and data are retained, THE Release_Process SHALL use them only for rollback and observation.
7. WHEN the owner gives that authorization after the verification in criterion 4, THE Release_Process SHALL remove only the obsolete V1 operational data named in it.
8. THE Release_Process SHALL preserve Git history, the `v1.0.0` tag and the archived V1 specs during any cleanup.
