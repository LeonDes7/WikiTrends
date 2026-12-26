# Methodology

See the [production V2 methodology](#v2-weekly-discovery-and-ingestion-spec-08).
The opening sections document V1 for rollback and historical interpretation.

WikiTrends measures attention to English Wikipedia pages. Repeat visits can count.
The figures cannot establish unique visitors, sales, players, customers, geography or
causation. Language editions cover readers in many countries. WikiTrends is independent
of the Wikimedia Foundation. See [data sources](DATA_SOURCES.md) for provenance.

## Daily observations and topic identity

V1 uses UTC per-article pageviews with the all-access and user filters. The default
backfill spans 1,096 inclusive days. Each topic has a Wikidata QID, one configured
category and a permanent slug. Its title set includes the primary title and distinct
manually configured former titles. Automatic redirect traffic is excluded in v1.
Article creation, moves and incomplete rename lists can affect the history.

The series starts on the first observed primary day. When the primary is observed,
we add observed counts from former titles. An absent former title contributes nothing.
If the primary is missing, the topic value is null even when a former title has views.
An observed zero stays zero. Each day's ingestion retries until at least 95% of primary
titles return values. Analytics use the latest date when at least 95% of topics active
by that date have observations. Later partial dates are excluded. Publication stops
when this date is more than three days old.

## Windows and rankings

ISO weeks start Monday and months start on the first. Sums include observed days only
and are null when no day was observed. A period is complete only with every calendar
day present, including the first and last. Peak uses the earliest maximum. The mean
uses observed days only. Both cover retained history through the cutoff.

Let D be the latest complete date. Each change equals current / baseline minus one.
A fraction of 0.10 means a 10% increase. All endpoints below are inclusive.

| Change | Current | Baseline | Minimum baseline views |
|---|---|---|---:|
| 1 day | D | D-1 | 100 |
| 7 days | D-6 to D | D-13 to D-7 | 700 |
| 30 days | D-29 to D | D-59 to D-30 | 3,000 |
| Year over year | D-29 to D | D-393 to D-364 | 3,000 |

Any absent day in either window makes the change null. The year comparison shifts
by 52 weeks to align weekdays. Trending uses the signed difference between the two
seven-day totals, with complete windows and no minimum baseline. Gainers and losers
order the seven-day fractional change from highest and lowest respectively.

Rankings cover **tracked topics only**. The index gives the universe size, category
of each topic and cutoff date. Overall and category ranks order daily views on D from
highest to lowest. All lists skip null metrics and break ties by ascending QID.
The homepage lists up to 20 per overall list and five per category.

## Optional dump study

Dump ingestion and top-list discovery are disabled by default. V1 rejects dump-based
transforms. The following criteria apply to a possible future source change.

The reconciliation study is pending. For comparable pairs with at least 10 API views,
measure exact equality, relative error (absolute difference divided by API views)
and bias (sum of dump views divided by sum of API views, minus one).
Switch only with at least 99% exact matches, p99 relative error at most 1%,
absolute overall bias at most 0.1%, absolute bias at most 0.5% in every stratum,
and known redirect behavior. These are acceptance thresholds, not results.

An absent `config/source_decision.yaml` selects the API. A decision inconsistent
with its measurements is a configuration error. Until the comparison is validated,
aggregate differences trigger warnings. The historical check needs seven earlier dates.

## V2 weekly discovery and ingestion (Spec 08)

The weekly leaderboard covers English Wikipedia titles that appear in Wikimedia's
daily all-access top 1,000. **Observed views are a partial count.** A title listed
on two days contributes only those two counts. Its other five days remain unknown.
The source can include automated traffic. Browser article charts use a separate
user-view series and can give different totals.

### Coverage and publication

Weeks run Monday through Sunday in UTC. Backfill covers the 54 weeks ending with
the latest week whose Sunday ended at least 72 hours ago. Stored days are reused
unless explicitly refreshed. Each day gets one initial request and up to two retries.
Invalid payloads are retained for inspection and excluded from ranking.

| Stored days | Before 72 hours have elapsed | At or after 72 hours |
| --- | --- | --- |
| 7 | Complete | Complete |
| 5 or 6 | Pending | Incomplete, with missing dates listed |
| 0 to 4 | Pending | Withheld |

Only complete and incomplete weeks can publish. For complete weeks the quality gate
checks the delivered row count before exclusions. Any day below 900 articles triggers
`volume_anomaly` and stops publication with exit code 4. Pending and withheld weeks
leave the previous leaderboard available. A published week requires an explicit
revision to change. Earlier snapshots preserve prior versions under the retention policy.

### Ranking and history

Normalize titles to NFC, replace spaces with underscores and apply the English
first-letter rule. For repeated date and title pairs, keep the latest successful
observation and flag the duplicate. Keep excluded rows for audit. Omit the main page,
the dash placeholder, non-article namespaces and [listed titles](config/exclusions.yaml)
from ranking.

Order by observed views descending, then observed days descending, best daily rank
ascending, mean daily rank rounded to two decimal places ascending, and title key in
code-point order. Daily ranks retain their published values. Assign consecutive weekly
ranks starting at 1 and keep at most 1,000 titles.

For movement, match page IDs when available and fall back to title keys if resolution
is missing. Titles sharing an ID remain separate and use the best previous rank.
A positive rank delta means rising, a negative delta means falling and zero means steady.
If the previous calendar week was unpublished, movement is unknown. Otherwise an
article absent last week is returning if seen earlier, or new within retained history
if unseen with at least four earlier published weeks. With less evidence it is unknown.
Streaks count consecutive appearances through the current week. A gap in publication
or the start of retained history censors the streak because its full length is unknown.

### Public audience exclusions

The public build applies [curated rules](web/src/lib/audienceRules.ts) to each
week and fills vacancies from eligible observed candidates when available.
It recomputes ranks, movement, streaks and entry status in chronological order.
Observed pageviews and original snapshots are unchanged. Coverage is limited
to known classifications. See the [review procedure](docs/runbooks/frontend.md).
