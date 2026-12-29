# Roadmap

Revised 2026-12-24: the original 13 specs are consolidated into 6.

## v1 scope

1,000 tracked English Wikipedia topics, 3 years of daily history, 14 categories, comparisons of
up to 3 topics, SteamDB-style dark interface on desktop and mobile, no accounts, $0/month.
Rankings are **among tracked topics only**. Daily automation is enabled only after owner approval.

## Specs

| #   | Spec                                | Status                               | Scope                                                                                |
| --- | ----------------------------------- | ------------------------------------ | ------------------------------------------------------------------------------------ |
| 01  | `01-project-foundation`             | Implemented                          | Tooling, CI, config, logging, lake, snapshots, run metrics                           |
| 02  | `02-wikimedia-ingestion`            | Implemented, pending live validation | Client, connectors, bronze, backfill, daily, study tooling                           |
| 03  | `03-warehouse-analytics-publishing` | Implemented offline                  | v1 ingestion defaults, dbt silver/gold, metrics, rankings, quality gate, JSON export |
| 04  | `04-frontend-rankings`              | Implemented offline                  | UI foundation, homepage, search, ranking and category pages                          |
| 05  | `05-topics-comparison`              | Implemented offline                  | Topic pages, charts, comparison of up to 3                                           |
| 06  | `06-deployment-polish`              | 6A complete offline, 6B pending      | Pages deploy, daily refresh, monitoring, SEO, security, docs, end-to-end tests       |

Order: 03 → 04 → 05 → 06. Phase 6A is complete. Phase 6B live validation, backfill, deployment and scheduling await owner approval.

## Original to revised mapping

| Original spec                | Revised | Notes                                                                      |
| ---------------------------- | ------- | -------------------------------------------------------------------------- |
| 01 Project foundation        | 01      | Unchanged                                                                  |
| 02 Wikimedia ingestion       | 02      | Unchanged; v1 defaults are applied by Spec 03 task 1                       |
| 03 Data warehouse            | 03      | Archived in `docs/archive/specs/03-data-warehouse/`                        |
| 04 Analytics engine          | 03      | Simple metrics only; archived in `docs/archive/specs/04-analytics-engine/` |
| 05 Data publishing           | 03      | JSON export; open-data Parquet release deferred                            |
| 06 Frontend foundation       | 04      |                                                                            |
| 07 Homepage and rankings     | 04      |                                                                            |
| 08 Topic pages               | 05      | Without CSV/PNG export and event annotations                               |
| 09 Comparison engine         | 05      | 3 topics instead of 5                                                      |
| 10 Historical time machine   | V2      |                                                                            |
| 11 Multilingual analytics    | V2      |                                                                            |
| 12 Deployment and monitoring | 06      | Simplified                                                                 |
| 13 Watchlists and sharing    | V2      |                                                                            |

The previous roadmap is kept in `docs/archive/roadmap-13-specs.md`.

## V2 backlog (not active requirements)

- Historical time machine
- Multilingual analytics
- Personal watchlists, custom dashboards, user accounts
- Social sharing cards and embeds
- CSV and PNG exports
- Advanced bot detection
- Wikidata event annotations
- Wikipedia-wide trend detection (needs daily dumps)
- Advanced statistical models (breakout scores; see archived Spec 04)
- Extensive production monitoring
- More than 3 years of history, more than 1,000 topics

## Gates before live data

1. Owner decisions D-S1 (Actions minutes), D-S2 (User-Agent contact), D-S3 (snapshot location).
2. Owner review of `config/categories.yaml`.
3. Opt-in live smoke test, then seed, then backfill.

The dump-versus-API study is required only if daily dumps are later proposed as the source.
