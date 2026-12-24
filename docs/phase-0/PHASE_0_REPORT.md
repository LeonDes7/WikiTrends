# Phase 0 Report — Research and Feasibility

Date: 2026-12-24 · Status: **for owner review** · Author: planning session (Kiro)

Labels used throughout:

- **[Verified]** observed by a live request or read in official docs on 2026-12-24.
- **[Documented]** stated in official docs, not exercised by us.
- **[Estimate]** a calculation from verified inputs; the inputs are shown.
- **[Assumption]** a belief we have not checked; listed so it can be checked.

Detailed source evidence: [DATA_SOURCES.md](../../DATA_SOURCES.md). Proposed design:
[ARCHITECTURE.md](../../ARCHITECTURE.md). Plan: [ROADMAP.md](../../ROADMAP.md).

---

## 1. Understanding of the project

WikiTrends is a public, free, open-source site that turns Wikimedia pageview data into rankings,
trend detection and historical exploration, presented with the density of SteamDB and the charting
of TradingView. It has two equal goals:

1. **A product people return to**: fast answers to "what is everyone looking up right now", "how
   does X compare to Y", and "what was popular on date D".
2. **A portfolio-grade data platform**: automated, idempotent, tested ingestion and modeling of a
   large public time-series dataset, operated for years at $0/month by one person.

Hard constraints I am designing against: $0 recurring cost, CC0/compatible data only, no paid or
LLM APIs, no accounts, no personal data, never fabricated numbers, minimal moving parts, and every
technology justified.

The constraint that shapes the architecture most is **"$0 and maintained by one person for years"**.
It rules out anything that must run continuously, and it favors designs where a failed day leaves
the site showing yesterday's correct data rather than an error.

## 2. Independent verification of sources

Summary (details and evidence in DATA_SOURCES.md):

| Source                    | Works?                          | Key finding                                                                                                                                               |
| ------------------------- | ------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Per-article pageviews API | Yes [Verified]                  | Full 2015-07-01 → yesterday history in one request (Einstein: 4,194 rows, 641 KB, 452 ms)                                                                 |
| Top-1,000 API             | Partly [Verified]               | **7.2 % of days returned 404 on first try** in a 346-day scan; some recover on retry, some persist. Your example date 2025-01-01 returns 404 today        |
| Rate limits               | Stricter in practice [Verified] | Documented 200 req/min for UA-identified clients, but we got 429s (`Retry-After` 3–15 s) at ~130 req/min sequential and a multi-minute penalty afterwards |
| Daily pageview dumps      | Yes [Verified]                  | One ~500 MB bz2 file/day covers every page on every wiki, with page IDs and access method. Published ~03:00 UTC, occasionally as late as ~16:00 UTC       |
| Monthly dumps             | Yes [Verified]                  | ~3.9 GB/month, per-day counts per page                                                                                                                    |
| MediaWiki Action API      | Yes [Verified]                  | 50 titles/request → normalization, redirects, missing pages, page IDs, QIDs                                                                               |
| Wikidata API + SPARQL     | Yes [Verified]                  | QIDs, sitelinks (e.g. Wuthering Waves → ja `鳴潮`), P31 classes                                                                                           |
| Licensing                 | CC0 [Verified]                  | Pageviews and Wikidata are CC0. Article text is CC BY-SA, so we will not reuse it                                                                         |

## 3. API limitations and data-quality issues

| #   | Issue                                                                                    | Evidence                                                                                   | Consequence for design                                                                                             |
| --- | ---------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------ |
| 1   | Rate limiting below the documented ceiling                                               | 429s at ~130 req/min [Verified]                                                            | Default 60 req/min, concurrency 1, session-wide slowdown on 429, request budget per run                            |
| 2   | Top endpoint gaps and flapping 404s; 404s are edge-cached for 600 s                      | [Verified]                                                                                 | Gap ledger with delayed retries; never treat a 404 day as "no trending pages"; repair from monthly dumps           |
| 3   | 404 means both "page does not exist" and "no data in range"                              | [Verified]                                                                                 | Resolve existence through the Action API before interpreting a 404                                                 |
| 4   | Renames split history across titles                                                      | `Facebook,_Inc.` vs `Meta_Platforms` [Verified]                                            | Topic = QID with a title set; sum titles per day                                                                   |
| 5   | Series start at article creation                                                         | Wuthering Waves starts 2024-03-29 [Verified]                                               | `before_creation` status, excluded from averages and peaks                                                         |
| 6   | Latest day not uniformly available across titles at the same moment                      | Meta_Platforms lagged one day [Verified]                                                   | Per-series freshness; rankings only use dates complete for the universe                                            |
| 7   | Zero-view days probably omitted                                                          | [Assumption]                                                                               | Distinguish `zero_implied` (page existed, absent row) from `missing` (source gap)                                  |
| 8   | Top list contains non-articles                                                           | Main_Page, Special:, Wikipedia:, Portal:, File:, Help: [Verified]                          | Namespace filter + configurable exclusion list                                                                     |
| 9   | Top list contains likely bot traffic labelled `user`                                     | `.xxx`, `XXX:_Return_of_Xander_Cage`, `XXXX_(beer)` in the top 13 on 2026-12-22 [Verified] | Heuristic flags (desktop/mobile share, one-day spikes, curated list); flag and explain rather than silently delete |
| 10  | Ties and fewer than 1,000 rows                                                           | 998–1,000 rows/day; 58 tied ranks on one day [Verified]                                    | Rank stored as given; dense re-rank after filtering                                                                |
| 11  | Dumps: rows without page_id may have 5 columns                                           | Readme [Verified]                                                                          | Parser handles both shapes; test both                                                                              |
| 12  | Dumps sorted by wiki, so `en.wikipedia` is mid-file                                      | [Verified]                                                                                 | Stream the whole file; never load it into memory                                                                   |
| 13  | Pageviews ≠ people; language ≠ country                                                   | Domain knowledge                                                                           | Methodology page and inline caveats                                                                                |
| 14  | Policies change: rate limits are "subject to experimentation"; R2 price rises 2027-01-01 | [Verified]                                                                                 | Keep the system portable and the request footprint small                                                           |

## 4. Recommended architecture and stack

Full description: ARCHITECTURE.md. The short version:

**Static-first.** A daily GitHub Actions job runs a Python CLI that ingests, transforms with
dbt-duckdb, validates, exports JSON, builds an Astro site and deploys it to Cloudflare Pages. The
lake (Parquet) persists in object storage between runs. Visitors only download static files.

**Yes, static-first removes the need for an always-running backend.** Every view in the MVP is
either precomputed (homepage, rankings, topic stats, leaderboards) or cheaply computed in the
browser from at most five precomputed topic files (comparisons, custom date ranges, moving
averages, normalization). The "public developer API" becomes the documented, versioned static JSON
under `/data/v1/` plus downloadable Parquet snapshots.

### Evaluation of your proposed stack

| Proposed                     | Verdict                                               | Reason                                                                                                                                                                                                                                              |
| ---------------------------- | ----------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Python ingestion             | **Keep**                                              |                                                                                                                                                                                                                                                     |
| Polars                       | **Drop**                                              | DuckDB already covers parsing, windowing and quantiles. Two dataframe engines means two sets of semantics to test. Add back only if a measured need appears                                                                                         |
| DuckDB                       | **Keep** (core)                                       | Runs in a CI runner, reads/writes Parquet and S3, has `median`/`quantile_cont` window functions for robust statistics                                                                                                                               |
| Parquet                      | **Keep**                                              |                                                                                                                                                                                                                                                     |
| dbt Core                     | **Keep**, via `dbt-duckdb`                            | SQL models with lineage, tests and unit tests are the clearest way to show modeling and DQ skills                                                                                                                                                   |
| Pandera                      | **Drop**                                              | It validates dataframes, and we will not have a dataframe layer. Pydantic at the boundary + dbt tests cover the same ground                                                                                                                         |
| GitHub Actions scheduling    | **Keep**, with mitigations                            | Free for public repos [Verified]. Risks: delayed/dropped cron runs at load peaks and auto-disable after 60 days without repo activity [Verified]. Mitigations: several idempotent cron slots, catch-up logic, keepalive workflow, freshness monitor |
| Cloudflare R2                | **Keep as primary lake store, pending your approval** | 10 GB, 1 M Class A, 10 M Class B free; egress free [Verified]. Requires enabling R2 on the account, which I believe needs a payment method on file [Assumption — confirm at signup]. Fallback with no card: GitHub Release assets                   |
| D1 or PostgreSQL             | **Drop**                                              | Nothing queries a database at request time. D1 free is 500 MB per DB and 5 GB per account [Verified], which our history would outgrow anyway                                                                                                        |
| FastAPI / Workers backend    | **Drop for MVP**                                      | No dynamic endpoints are needed. A Worker may return later for OG share images or a query API                                                                                                                                                       |
| React + TypeScript           | **Keep**, inside **Astro**                            | A plain SPA gives every topic URL the same empty HTML, which hurts search indexing and link previews, and sharing is a stated goal. Astro pre-renders real pages and hydrates React components only where needed                                    |
| Tailwind                     | **Keep**                                              |                                                                                                                                                                                                                                                     |
| ECharts                      | **Keep**                                              | dataZoom, large datasets, `getDataURL` for PNG export. TradingView Lightweight Charts is weaker for multi-series comparison and annotations                                                                                                         |
| Pytest / Vitest / Playwright | **Keep**, add Hypothesis, axe-core, dbt unit tests    |                                                                                                                                                                                                                                                     |
| Cloudflare Pages             | **Keep**                                              | Static requests free and unlimited [Verified]. Watch the **20,000-file** limit and 25 MiB/file [Verified]                                                                                                                                           |

### Additions

| Addition                                       | Purpose                                                                   |
| ---------------------------------------------- | ------------------------------------------------------------------------- |
| `uv`                                           | Reproducible Python environments and lockfile                             |
| `httpx` + custom limiter                       | Compliance features are core logic, so they should be our own tested code |
| Pydantic v2                                    | Boundary validation and export contracts                                  |
| JSON Schema in `schemas/` → generated TS types | One contract shared by pipeline and frontend                              |
| MiniSearch                                     | Client-side search without a backend                                      |
| `idb-keyval`                                   | Watchlists in IndexedDB                                                   |
| ruff, mypy, pre-commit; ESLint, Prettier       | Consistent quality gates                                                  |
| pnpm                                           | Frontend dependency management                                            |

## 5. Alternative architectures

| Option                            | Summary                                                                      | Pros                                                                                                           | Cons                                                                                                                          | Verdict                                                      |
| --------------------------------- | ---------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------ |
| **A. Static-first (recommended)** | Actions → DuckDB/dbt → Parquet lake → JSON → Pages                           | $0, nothing to keep alive, fails safe (stale, not broken), portable, cheap to reason about                     | Data latency is one day (the source's latency anyway); free-form queries impossible; file-count limits need sharding at scale | **Choose**                                                   |
| B. Edge API                       | Workers + D1 (or R2 Parquet) answering queries                               | Arbitrary queries, smaller deploys                                                                             | Free Workers: 100k req/day, 10 ms CPU [Verified]; D1 500 MB/DB [Verified]; per-visitor compute; harder caching                | Revisit for a public query API                               |
| C. Classic server                 | FastAPI + PostgreSQL on a free VM                                            | Familiar, flexible                                                                                             | Always-on box to patch and monitor; free VM tiers get reclaimed or changed; single point of failure                           | Reject for a long-lived $0 project                           |
| D. Cloud warehouse                | BigQuery/Snowflake + dbt                                                     | Strong résumé keywords, scale                                                                                  | Card and spend risk, vendor lock-in, unnecessary at this data size (< 10 GB)                                                  | Reject                                                       |
| E. Wikimedia Toolforge            | Run ingestion on Wikimedia Cloud Services                                    | Exempt from API rate limits [Verified, rate-limit page]; dumps mounted locally [Assumption]; community-aligned | Account approval; Toolforge terms; less "cloud infrastructure" signal                                                         | **Plan B** if rate limits or dump downloads become a problem |
| F. A + Worker                     | Static plus a small Worker for OG images / live lookup of untracked articles | Better sharing, optional freshness                                                                             | More surface area, quota to monitor                                                                                           | Phase 3+                                                     |

Within option A, the lake store choice:

| Store                     | Pros                                                                           | Cons                                                                                   |
| ------------------------- | ------------------------------------------------------------------------------ | -------------------------------------------------------------------------------------- |
| **R2**                    | S3 API, DuckDB `httpfs` reads it directly, same vendor as hosting, free egress | Account setup, probably a card on file; 1 M Class A ops/month free                     |
| GitHub Release assets     | No new account, public by default (doubles as open-data download)              | 2 GiB per asset [Documented]; whole-file replace semantics; awkward as a mutable store |
| Hugging Face dataset repo | Free, public, great for open data                                              | Extra account/token; git-LFS semantics                                                 |
| Actions cache             | Zero setup                                                                     | Evicted after 7 days unused; not a source of truth                                     |

## 6. Data model

```mermaid
erDiagram
  TOPIC ||--o{ TOPIC_TITLE : "has title set"
  TOPIC ||--o{ TOPIC_CATEGORY : "classified as"
  CATEGORY ||--o{ TOPIC_CATEGORY : ""
  CATEGORY ||--o{ CATEGORY : "parent of"
  ENTITY ||--o| TOPIC : "QID identifies"
  ENTITY ||--o{ SITELINK : "has"
  PAGE ||--o{ TOPIC_TITLE : "is"
  PAGE ||--o{ PAGEVIEWS_DAILY : "receives"
  PROJECT ||--o{ PAGE : "contains"
  PROJECT ||--o{ WIKI_TOP_DAILY : "ranks"
  TOPIC ||--o{ TOPIC_DAILY : "aggregates to"
  TOPIC ||--|| TOPIC_STATS : "summarized by"
  RUN ||--o{ REQUEST_LOG : "made"
  RUN ||--o{ DQ_RESULT : "checked"
  RUN ||--o{ GAP : "found or closed"
```

Silver (source grain, conformed):

| Table             | Grain / key                                     | Notes                                                                                                                                                                                  |
| ----------------- | ----------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `projects`        | `project`                                       | `en.wikipedia`, language code, display name                                                                                                                                            |
| `pages`           | `project, title_key, observed_date`             | page_id, namespace, is_redirect, redirect_target, qid. Snapshot history from the Action API                                                                                            |
| `entities`        | `qid`                                           | English label and description (CC0), P31 list, sitelink count, `modified`                                                                                                              |
| `sitelinks`       | `qid, project`                                  | title per language edition                                                                                                                                                             |
| `pageviews_daily` | `project, title_key, date, agent, access`       | views, page_id (nullable), `source` (`api`, `dump_daily`, `dump_monthly`, `api_fallback`), `run_id`. Partitioned `project/month`. Source precedence configurable; disagreements logged |
| `wiki_top_daily`  | `project, date, access, source_rank, title_key` | views, `source` (`top_api`, `dump_daily`)                                                                                                                                              |

Gold (analytics, rebuilt each run at MVP scale):

| Table                   | Grain                   | Main columns                                                                                                                                        |
| ----------------------- | ----------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------- |
| `dim_topic`             | topic                   | topic_id, qid, slug, label, description, primary_category, subcategory, primary_project, primary_title, wiki_url, tracked_since, tracking_reason    |
| `dim_category`          | category                | category_id, name, parent_id, sort_order                                                                                                            |
| `bridge_topic_category` | topic × category        | source (`wikidata`, `manual`), is_primary                                                                                                           |
| `topic_title_set`       | topic × project × title | role (`primary`, `former`, `redirect`), valid_from, valid_to                                                                                        |
| `fct_topic_daily`       | topic × project × date  | views (nullable), observation_status, ma7, ma28, median28, mad28, pct_1d, pct_7d, pct_30d, robust_z, breakout_score, rank_tracked, rank_in_category |
| `agg_topic_stats`       | topic × project         | latest_date, latest_views, total_7d/30d/365d, avg_daily, peak_views, peak_date, first_date, days_observed, days_missing                             |
| `fct_wiki_leaderboard`  | project × date × rank   | title, views, topic_id (nullable), excluded, exclusion_reason, automation_flag                                                                      |
| `agg_category_daily`    | category × date         | total_views, n_topics, leader_topic_id                                                                                                              |
| `fct_breakouts`         | topic × date            | score and each component, for transparency                                                                                                          |
| `agg_on_this_day`       | month-day × year        | top topics per past year                                                                                                                            |

Ops (append-only, one file per run): `runs`, `request_log`, `gap_ledger`, `dq_results`,
`partition_manifest` (dataset, partition, row_count, content hash, run_id).

Conventions: `title_key` = NFC-normalized, spaces → underscores, first letter upper-cased (enwiki
rule; other wikis per their case setting). Dates are UTC calendar days. Views are `BIGINT`.

## 7. Ingestion and incremental processing

**Topic universe (MVP target ~2,000 topics, raise to 5,000 after launch):**

1. Category seeds: per category, WDQS query for items of the mapped Wikidata classes that have an
   enwiki sitelink, ordered by sitelink count, capped per category.
2. Discovery: articles that entered the Wikipedia-wide daily top list in the last 90 days and have
   a QID.
3. Manual YAML: additions, removals, category overrides.

**Backfill (one-off, resumable):**

| Step                                                       | Requests                        | At 60 req/min |
| ---------------------------------------------------------- | ------------------------------- | ------------- |
| Resolve titles/QIDs (50 per call)                          | ~100 for 5,000 topics           | ~2 min        |
| Wikidata entities (50 per call)                            | ~100                            | ~2 min        |
| Redirects per topic (`prop=redirects`)                     | ~5,000 (batched where possible) | ≤ 85 min      |
| Per-article full history, primary titles                   | 5,000                           | ~85 min       |
| Per-article full history, material redirects/former titles | ~1,000–5,000 [Estimate]         | 17–85 min     |
| Top-1,000 history, 2015-07-01 → today                      | ~4,200 + retries                | ~75 min       |

All of it fits in a handful of backfill jobs under the 6 h job limit [Verified]. Each request is
recorded in `request_log`; a rerun skips keys already stored in bronze.

**Daily (incremental):**

1. Determine target days: every day after the last published day up to the latest day available
   at the source (catch-up is automatic after outages).
2. For each day: stream the daily `-user` dump → keep `en.wikipedia` rows for (a) tracked title
   sets and (b) the top N=5,000 articles by views after namespace filtering → bronze Parquet with
   file URL, size and checksum.
3. If the dump is not yet published at the last cron slot, fetch tracked titles from the
   per-article API (`api_fallback`) and leave the dump job queued for the next run to reconcile.
4. Refresh metadata for new or changed titles (Action API, Wikidata) — usually tens of requests.
5. Retry open entries in the gap ledger whose backoff has expired.
6. Rebuild silver partitions for affected months (overwrite), rebuild gold, run DQ, export, deploy.

**Selective reprocessing:** `wikitrends rebuild --dataset pageviews_daily --from 2024-01 --to 2024-03`
re-derives silver from bronze for those partitions only; gold always rebuilds.

## 8. Cost estimates

### Storage [Estimate]

Inputs: 4,194 days of history [Verified]; full-history JSON 641 KB raw for a high-traffic title
[Verified]; Parquet of sorted integer time series typically compresses to a few bytes per row
[Assumption, benchmark in Phase 1].

| Item                                                        | Rows      | Size                                             |
| ----------------------------------------------------------- | --------- | ------------------------------------------------ |
| Silver pageviews, 5,000 topics × ~1.3 titles × ≤ 4,194 days | ≤ 27 M    | 80–150 MB                                        |
| Silver top history, 4,194 days × 1,000                      | 4.2 M     | 30–60 MB                                         |
| Bronze API responses (gzip)                                 | —         | 150–300 MB                                       |
| Bronze dump extracts (tracked + top 5,000 only)             | ~12 k/day | ~0.5 MB/day → ~200 MB/year                       |
| Gold (rebuildable; persisted latest only)                   | ~27 M     | 0.3–0.8 GB (float metric columns compress worse) |
| **MVP lake total**                                          |           | **~0.6–1.5 GB** (R2 free tier: 10 GB)            |

### Site and bandwidth [Estimate]

- Files: ~5,000 topic pages + ~5,000 topic JSON + ~140 monthly leaderboard files + ~200 others ≈
  10,300 files at 5,000 topics. Limit: 20,000 [Verified]. That is why the scale trigger in
  ARCHITECTURE.md §9 exists.
- Per visit: ~150–250 KB gzip JS/CSS first load, 5–20 KB per topic JSON.
- 3,000 visitors/day × 4 pages ≈ 1–2 GB/day. Pages static requests are free and unlimited [Verified].

### Compute [Estimate]

| Task                                                               | Time per run                                                    |
| ------------------------------------------------------------------ | --------------------------------------------------------------- |
| Download daily dump (≈ 500 MB at 3.7 MB/s measured on a home line) | 2–3 min                                                         |
| Decompress + filter (12.8 MB/s compressed, single core, measured)  | ~1 min                                                          |
| Metadata refresh, gap retries                                      | 1–3 min                                                         |
| dbt build (≤ 27 M rows)                                            | 1–3 min                                                         |
| Export, Astro build, deploy                                        | 3–6 min                                                         |
| **Daily total**                                                    | **~10–20 min**, free on public-repo standard runners [Verified] |

### Cost by scale

| Scale                                                      | What changes                                                                                                                                                                           | Monthly cost                                                                                      |
| ---------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------- |
| MVP: ≤ 5k topics, English, `*.pages.dev`                   | Nothing paid                                                                                                                                                                           | **$0**                                                                                            |
| Growth: ≤ 20k topics, 3–4 languages                        | Topic JSON moves to R2 behind a custom domain (file limit)                                                                                                                             | **$0** + domain ≈ $10–15/year [Assumption: typical .com price] — **needs your approval**          |
| Large: 100k topics, 7 languages, thousands of visitors/day | 1–3 B silver rows (2–5 GB); per-topic files must be sharded so daily writes stay under 1 M Class A ops/month (100k files/day would be ~3 M ops ≈ $9/month at $4.50/M [Verified price]) | **$0–2/month** if sharded and under 10 GB; otherwise Workers Paid ($5/month) — **needs approval** |

The daily dump is one file regardless of topic count or language, so ingestion cost barely grows
with scale. That is the main reason to use dumps for daily increments.

## 9. Repository structure

```
wikitrends/
├── AGENTS.md                 # entry point for any AI assistant (Kiro, Codex, ...)
├── README.md  ARCHITECTURE.md  DATA_SOURCES.md  ROADMAP.md
├── DATA_DICTIONARY.md  METHODOLOGY.md  CONTRIBUTING.md  SECURITY.md
├── DEPLOYMENT.md  CHANGELOG.md  LICENSE                 # created in Spec 01
├── .kiro/
│   ├── steering/             # thin wrappers that include docs/guidelines/*
│   └── specs/NN-name/        # requirements.md, design.md, tasks.md
├── .github/workflows/        # ci, daily, backfill, monitor, keepalive
├── config/                   # topics/*.yaml, categories.yaml, exclusions.yaml, pipeline.yaml
├── pipeline/                 # Python package (uv project)
│   ├── src/wikitrends/
│   │   ├── cli.py  config.py  logging.py
│   │   ├── http/             # client, limiter, retry, cache
│   │   ├── sources/          # pageviews_api, top_api, dumps, mediawiki, wikidata
│   │   ├── lake/             # local + S3 storage, bronze writer, manifests
│   │   ├── quality/          # non-dbt checks, publish gate
│   │   ├── export/           # JSON contract writers
│   │   └── ops/              # runs, request log, gap ledger
│   └── tests/                # unit/ integration/ replay/ fixtures/
├── warehouse/                # dbt project (staging → intermediate → marts, seeds, tests)
├── schemas/                  # JSON Schemas for /data/v1 contracts
├── web/                      # Astro + React + TS + Tailwind
│   ├── src/{pages,components,lib,styles}/
│   └── tests/{unit,e2e}/
├── docs/
│   ├── guidelines/           # product, conventions, data policy (shared by all agents)
│   ├── phase-0/              # this report
│   ├── diagrams/  runbooks/  benchmarks/  adr/
└── research/                 # Phase 0 scripts and raw evidence
```

## 10. Roadmap

See [ROADMAP.md](../../ROADMAP.md) for phases, the spec catalog with dependencies, and the
four-week MVP schedule.

## 11. Technical risks

| Risk                                                    | Likelihood             | Impact             | Mitigation                                                                                                              |
| ------------------------------------------------------- | ---------------------- | ------------------ | ----------------------------------------------------------------------------------------------------------------------- |
| Wikimedia rate limits tighten further                   | Medium                 | High               | Dumps for daily volume; 60 req/min default; budgets; Toolforge as Plan B; contact `bot-traffic@wikimedia.org` if needed |
| Top endpoint gaps                                       | Certain                | Medium             | Gap ledger, retries, dump-derived leaderboards, coverage disclosed per date                                             |
| Bot traffic pollutes rankings                           | Certain                | High (credibility) | Exclusion rules, heuristics, visible "possible automated traffic" flag, manual list                                     |
| Renames/redirects distort history                       | Certain                | Medium             | Title sets; page_id from dumps once verified                                                                            |
| Daily dump late or malformed                            | Medium                 | Low                | Four cron slots; API fallback for tracked topics; parser tests for both row shapes                                      |
| GitHub cron delayed, dropped, or auto-disabled          | Medium                 | Medium             | Off-peak minutes, idempotent catch-up, keepalive, freshness monitor, visible freshness badge                            |
| Free-tier terms change                                  | Medium                 | Medium             | Portable formats and S3 API; static output deployable to any static host                                                |
| Pages 20k-file limit                                    | Certain at ~7k+ topics | Medium             | Monthly leaderboard bundles; R2 for topic data at the trigger                                                           |
| Wrong Wikidata classification                           | High                   | Medium             | Class map as a reviewed seed, per-topic overrides, precision spot-checks in CI                                          |
| Breakout method gives misleading results                | Medium                 | High               | Minimum-traffic floors, MAD floor, backtests on known events, methodology published                                     |
| Scope creep in 4 weeks                                  | High                   | High               | Fixed MVP scope (ROADMAP.md); everything else is Phase 3                                                                |
| Showing invented numbers by accident (fixtures leaking) | Low                    | Very high          | Fixtures only under `tests/`; production build fails if data is not produced by a pipeline run with a run_id            |
| Trademark confusion                                     | Low                    | Medium             | No Wikimedia logos; disclaimer; name check before launch                                                                |
| Single maintainer                                       | Certain                | Medium             | Runbooks, AGENTS.md, simple architecture                                                                                |

## 12. Differentiation

Most tools show one title's raw daily line. Concrete ways to be better:

1. **Rename- and redirect-aware history.** A topic's chart does not drop to zero when the article
   is renamed (Facebook → Meta). This is a direct, demonstrable correctness win.
2. **Event annotations from Wikidata at no cost.** Release dates (P577), death dates (P570),
   inception (P571) and similar dates are drawn on the chart, which explains many spikes without
   any LLM.
3. **Transparent breakout scores.** Every breakout shows its baseline, MAD, z-score and thresholds.
4. **Honest coverage.** Every ranking states its universe, coverage and gaps; a public status page
   shows pipeline health and freshness.
5. **SteamDB-style records.** "Highest single day in category", "longest streak in top 10",
   all-time peaks per category.
6. **Open data.** CC0 Parquet snapshots and a documented static JSON API.
7. **Cross-language view** keyed by QID, normalized by each edition's total traffic.
8. **Wikipedia-wide breakout radar** (Phase 3): because the daily dump covers every article, we can
   detect breakouts outside the tracked set with a rolling 60-day window.
9. **Embeddable charts** for bloggers and forums.

## 13. Four-week MVP

In scope:

- ~2,000 tracked English topics across the 14 categories, full history backfilled
- Daily automated updates (dump-based) with API fallback
- Wikipedia-wide daily leaderboard (from dumps going forward, top API for history, gaps disclosed)
- Homepage: most viewed (Wikipedia-wide and tracked), trending, fastest growing, biggest declines,
  breakouts v1, category highlights, on this day, freshness badge, search
- Ranking tables with rank, topic, category, daily views, 1d/7d/30d change, peak, sparkline
- Topic pages: stats, chart (7D–Max, custom range, zoom, MA7/MA28, peak marker), CSV + PNG export,
  Wikipedia link, related topics (same category)
- Compare up to 5 topics: absolute and normalized, summary statistics, shareable URL
- Category ranking pages
- Methodology and About pages, dark theme, responsive, keyboard accessible
- Public deployment on `*.pages.dev`; CI; DQ gate; core docs

Deferred to Phase 3: full time machine UI (MVP ships "on this day" plus a basic date leaderboard
page if time allows), multilingual, watchlists, share cards/OG images, light mode, Wikipedia-wide
radar, monthly-dump repair, embeds.

## 14. Changes to the original proposal

1. **Daily ingestion from dumps, not the per-article API.** One file covers every article; flat
   cost; avoids the rate limits we hit.
2. **Do not treat the top-1,000 API as complete or clean.** Gaps and bot traffic are verified.
3. **No backend, no serving database.** Precomputed static JSON is the API.
4. **Drop Polars and Pandera.** DuckDB + dbt tests + Pydantic cover the needs with fewer engines.
5. **Astro + React islands instead of a React SPA**, so topic pages are indexable and shareable.
6. **Topic identity = Wikidata QID + title set**, with stable slugs.
7. **Full-refresh gold at MVP scale.** Incremental where it matters (ingestion, silver partitions);
   incremental dbt models only when a benchmark justifies them.
8. **Start with ~2,000 topics**, grow to 5,000 after the pipeline is proven.
9. **A thin CLI instead of Airflow.** No scheduler server; GitHub Actions calls one command.
10. **Spec list adjusted:** "Data serving and API layer" becomes "Data publishing and contracts";
    a 13th spec covers watchlists and sharing, which had no home.
11. **Rate-limit default of 60 req/min**, not the documented 200.

## 15. Decisions needed from you (resolved, see §16)

| #   | Question                                                                                                              | My recommendation                                            |
| --- | --------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------ |
| D1  | Lake storage: enable Cloudflare R2 (likely needs a card on file; expected $0) or use GitHub Release assets (no card)? | R2                                                           |
| D2  | Custom domain now (~$10–15/year) or `*.pages.dev` until growth requires it?                                           | `pages.dev` for MVP                                          |
| D3  | Code license                                                                                                          | Apache-2.0 (explicit patent grant); data outputs CC0         |
| D4  | Contact for the User-Agent string (email or URL)                                                                      | A project email or the GitHub repo URL                       |
| D5  | Project name: keep "WikiTrends"? I have not checked for existing projects or trademark conflicts                      | Run a name search before public launch                       |
| D6  | Python version                                                                                                        | 3.12 (widest wheel support for dbt); revisit 3.13 in Spec 01 |
| D7  | MVP topic count                                                                                                       | ~2,000 at launch                                             |
| D8  | Later: allow browser-side live lookups of untracked articles (one Wikimedia request per user action, cached)?         | Yes in Phase 3, clearly labelled                             |
| D9  | Local development: native Windows or WSL2?                                                                            | Native works for Python/Node; CI runs Linux                  |
| D10 | GitHub owner/repo name                                                                                                | —                                                            |

## 16. Owner decisions (2026-12-24)

| # | Decision |
|---|---|
| D1 | Lake snapshots in **GitHub Releases**, with a storage layer that makes a later move to R2 straightforward. Raw daily dumps are not retained indefinitely; retention, recovery and lifecycle are documented in `docs/storage-lifecycle.md` |
| D2 | Free `*.pages.dev` domain. No custom domain, no paid services |
| D3 | Apache-2.0 for code; CC0 for eligible published analytics data; third-party attribution preserved (`NOTICE`, `DATA_LICENSE.md`) |
| D4 | User-Agent contact = public GitHub repository URL (contact via issues), configurable by environment; no personal e-mail |
| D5 | Keep "WikiTrends" as working title; finalize branding before public release |
| D6 | Python 3.12 |
| D7 | ~2,000 tracked English topics at launch, architecture ready for more topics and languages |
| D8 | Not decided yet (browser-side live lookups; Phase 3) |
| D9 | WSL2 preferred, Windows compatibility maintained; uv; GitHub Actions |
| D10 | Public repository named `wikitrends` |

Additional owner requirements A–F (data consistency, pipeline reliability, data quality,
infrastructure tracking, portfolio quality, workflow) are mapped to mechanisms and specs in
`ARCHITECTURE.md` §9.
