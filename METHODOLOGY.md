# Methodology

This document will describe every published statistic: sources, formulas, thresholds,
processing logic, licensing and limitations. It is written alongside the code that computes them:

| Section | Written in |
|---|---|
| Sources, agent and access filters, dump/API reconciliation | Spec 02 |
| Topic identity, renames, redirects, missing-data rules | Spec 03 |
| Growth, rankings, peaks, breakout detection, automated-traffic flags, backtest | Spec 04 |
| Multilingual normalization | Spec 11 |

No statistics are published yet. The planned definitions are in
`.kiro/specs/04-analytics-engine/requirements.md`, and the caveats every page must carry are in
`docs/guidelines/product.md`.

## Daily pageviews

Tracked articles use Wikimedia per-article pageviews with all-access and user filters.
Dates are UTC. Missing responses stay distinct from observed zero views. Top lists
supply discovery candidates. Metadata comes from MediaWiki and Wikidata. Extracts
retain tracked titles, listed redirects and the configured highest-ranked main-namespace
titles. Apply the redirect share threshold after extraction so the counts are available.

The reconciliation study is pending. For comparable pairs with at least 10 API views,
measure exact equality, relative error (absolute difference divided by API views)
and bias (sum of dump views divided by sum of API views, minus one).
Switch only with at least 99% exact matches, p99 relative error at most 1%,
absolute overall bias at most 0.1%, absolute bias at most 0.5% in every stratum,
and known redirect behavior. These are acceptance thresholds, not results.

An absent `config/source_decision.yaml` selects the API. A decision inconsistent
with its measurements is a configuration error. Until the comparison is validated,
aggregate differences trigger warnings. The historical check needs seven earlier dates.
