# Methodology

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
