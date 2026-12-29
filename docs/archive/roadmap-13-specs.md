# Roadmap

Status: Phase 0 approved 2026-12-24. Phase 1 in progress: Spec 01 implemented, awaiting review.

## Phases

| Phase                    | Goal                                                                  | Exit criteria                                                                       |
| ------------------------ | --------------------------------------------------------------------- | ----------------------------------------------------------------------------------- |
| 0 — Research             | Verify sources, choose architecture, write specs                      | Done 2026-12-24 (decisions recorded in the Phase 0 report §16) |
| 1 — Data infrastructure  | Reliable, idempotent pipeline producing gold tables from real data    | Backfill of ~2,000 topics done; daily run green 5 days in a row; replay test passes |
| 2 — MVP                  | Public site with homepage, rankings, topic pages, compare, categories | Deployed on `*.pages.dev`; Playwright + axe pass; methodology published             |
| 3 — Advanced             | Time machine, multilingual, watchlists, sharing, Wikipedia-wide radar | Each spec's completion criteria met                                                 |
| 4 — Production readiness | Performance, security review, monitoring, docs, open-source release   | v1.0.0 tagged; SECURITY.md, CONTRIBUTING.md, runbooks complete                      |

## Spec catalog

Completed specs live in [the engineering archive](specs/). Active specs live in
[docs/specs](../specs/) as plain Markdown (`requirements.md`, `design.md`,
`tasks.md`) so any tool can read them. Specs 01–04 are fully written. Specs 05–13 are scoped here
and will be written in full when their dependencies are close to done, so they reflect what
Phase 1 actually learns.

| #   | Spec                         | Phase         | Depends on | Scope summary                                                                                                                                                        | Status      |
| --- | ---------------------------- | ------------- | ---------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------- |
| 01  | `01-project-foundation`      | 1             | —          | Monorepo, uv/pnpm, lint/type/test tooling, CI, config system, structured logging, working lake, GitHub Releases snapshots (atomic publish, rollback, retention), run metrics, docs, license | **Implemented** |
| 02  | `02-wikimedia-ingestion`     | 1             | 01         | Compliant HTTP client, per-article/top/Action/Wikidata connectors, daily dump streamer, bronze writer, request log, gap ledger, topic seeding, backfill + daily CLIs | **Written** |
| 03  | `03-data-warehouse`          | 1             | 01, 02     | dbt-duckdb project, silver models, identity (QID + title sets), categories, gold facts/dims, DQ tests, partition overwrite, replay test                              | **Written** |
| 04  | `04-analytics-engine`        | 1–2           | 03         | Growth metrics, rankings (tracked vs wiki), peaks/records, breakout detection with documented, tested methodology, bot heuristics                                    | **Written** |
| 05  | `05-data-publishing`         | 2             | 03, 04     | JSON Schemas, Pydantic export, `/data/v1` layout, file-count budget, publish gate, freshness manifest, Parquet open-data snapshot                                    | Scoped      |
| 06  | `06-frontend-foundation`     | 2             | 05         | Astro + React + TS + Tailwind, design tokens (dark default), layout/nav, data loading, number formatting, accessible table and chart primitives, search              | Scoped      |
| 07  | `07-homepage-rankings`       | 2             | 06         | Homepage modules, sortable ranking tables with sparklines, category ranking pages, universe labels                                                                   | Scoped      |
| 08  | `08-topic-pages`             | 2             | 06         | Topic page stats, chart ranges/zoom/MA/peaks/custom ranges, CSV/PNG export, related topics, Wikidata event annotations                                               | Scoped      |
| 09  | `09-comparison-engine`       | 2             | 08         | Up to 5 topics, absolute/normalized, peaks, averages, growth, share of interest, consistency (CV), URL state                                                         | Scoped      |
| 10  | `10-historical-time-machine` | 3             | 05, 07     | Date picker, daily/yearly leaderboards with coverage disclosure, year-over-year, "on this day"                                                                       | Scoped      |
| 11  | `11-multilingual-analytics`  | 3             | 03, 08     | zh/ja/ko/es/fr/de via QID sitelinks, per-edition normalization, language distribution                                                                                | Scoped      |
| 12  | `12-deployment-monitoring`   | 2 (basic) → 4 | 05         | Pages deploy, cron slots, keepalive, freshness monitor, failure notifications (e-mail + auto-opened issue), status page, weekly snapshot prune, runbooks, site rollback | Scoped      |
| 13  | `13-watchlists-sharing`      | 3             | 08, 09     | IndexedDB watchlists and dashboards, change highlights, share cards, OG images, embeds                                                                               | Scoped      |

## Four-week MVP schedule (winter break)

Assumes full-time work. Each week ends with something running on real data.

| Week | Specs                | Deliverable                                                                                                                                                                                       |
| ---- | -------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1    | 01, 02               | Repo + CI green. HTTP client with limiter/retry/cache tested. Top history backfill running. Topic seeding for ~2,000 topics. Per-article backfill done. Daily dump streamer works on one real day |
| 2    | 03, 04               | Silver + gold built by dbt from the real lake. DQ gate. Rankings, growth, peaks, breakout v1 with tests. Daily workflow running unattended                                                        |
| 3    | 05, 06, 07, start 08 | JSON contracts + schemas. Astro site with homepage, rankings, category pages, search. Topic page skeleton                                                                                         |
| 4    | 08, 09, 12 (basic)   | Topic charts and exports. Compare. Methodology/About. Public deploy. Playwright + axe. README/ARCHITECTURE/METHODOLOGY final                                                                      |

Buffer: if week 2 slips, drop breakout v1 to "fastest growing" only and move breakouts to Phase 3.

## Out of MVP (Phase 3+)

Full time machine, multilingual, watchlists, share cards and OG images, light mode, Wikipedia-wide
breakout radar, monthly-dump gap repair, embeds, topic count > 5,000, optional custom domain/R2
serving.
