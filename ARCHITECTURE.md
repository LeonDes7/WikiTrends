# Architecture

Status: **Approved by the owner 2026-12-24.** Implemented so far: Spec 01 (foundation, working
lake, GitHub Releases snapshots, run metrics, CI). Everything else is designed, not built.
Rationale, alternatives and cost estimates: [docs/phase-0/PHASE_0_REPORT.md](docs/phase-0/PHASE_0_REPORT.md).
Source facts: [DATA_SOURCES.md](DATA_SOURCES.md).

## 1. Summary

WikiTrends is a **static-first batch analytics system**. A scheduled Python pipeline pulls Wikimedia
pageview data once a day, builds a small Parquet lakehouse with DuckDB and dbt, precomputes every
number the website shows, and publishes versioned JSON files plus a statically generated site to
Cloudflare Pages. There is no always-on server and no database that visitors query. Visitors never
cause a request to Wikimedia.

```mermaid
flowchart LR
  subgraph Wikimedia
    A1[Pageviews API<br/>per-article, top]
    A2[pageview_complete dumps<br/>daily + monthly]
    A3[MediaWiki Action API<br/>redirects, page ids]
    A4[Wikidata<br/>QIDs, classes, sitelinks]
  end

  subgraph GH[GitHub Actions - scheduled and manual]
    I[ingest<br/>Python CLI] --> B[(bronze<br/>raw NDJSON.gz / Parquet)]
    B --> T[transform<br/>dbt-duckdb]
    T --> S[(silver Parquet)]
    S --> T2[marts<br/>dbt-duckdb]
    T2 --> G[(gold Parquet)]
    G --> Q{quality gate}
    Q -- pass --> E[export<br/>JSON contracts]
    Q -- fail --> K[keep last good publish<br/>open issue]
  end

  A1 & A2 & A3 & A4 --> I
  B & S & G <--> L[(GitHub Releases<br/>versioned lake snapshots)]
  E --> W[Astro build<br/>SSG + React islands]
  W --> P[Cloudflare Pages CDN]
  P --> U[Browser<br/>ECharts, IndexedDB watchlist]
```

## 2. Components

| Component           | Choice                                                                              | Engineering purpose                                                                |
| ------------------- | ----------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------- |
| Language (pipeline) | Python 3.12, managed by `uv`                                                        | One language for ingestion, orchestration, export                                  |
| HTTP client         | `httpx` + own token-bucket limiter, retry, `Retry-After`, on-disk response cache    | Wikimedia compliance is a first-class feature                                      |
| Boundary validation | Pydantic v2 models for every external response and every exported JSON              | Fail fast on upstream schema drift; contract for the frontend                      |
| Analytical engine   | DuckDB                                                                              | Columnar SQL on Parquet, window functions, quantiles, runs in a CI runner          |
| Transformations     | dbt Core + `dbt-duckdb`                                                             | Versioned SQL models, lineage, generic + unit tests, docs                          |
| Storage format      | Apache Parquet (zstd), Hive-style partitions                                        | Cheap, portable, readable by any engine                                            |
| Lake storage | Versioned snapshots in **GitHub Releases** (owner decision); backend interface ready for Cloudflare R2 | Persist bronze/silver/gold between ephemeral CI runs; atomic publish and rollback ([docs/storage-lifecycle.md](docs/storage-lifecycle.md)) |
| Orchestration       | Thin CLI (`wikitrends run daily`) invoked by GitHub Actions cron                    | Deterministic step graph without running a scheduler server                        |
| Data quality        | dbt tests, dbt unit tests, custom Python checks (freshness, volume, reconciliation) | Gate publication on data correctness                                               |
| Frontend            | Astro (static generation) + React islands + TypeScript                              | Real HTML per topic for SEO and link previews; React where interactivity is needed |
| Styling             | Tailwind CSS with design tokens (dark default)                                      | Dense, consistent UI                                                               |
| Charts              | Apache ECharts (tree-shaken)                                                        | Zoom/pan, large series, image export                                               |
| Tables              | TanStack Table                                                                      | Sorting, virtualization for dense tables                                           |
| Client search       | MiniSearch over a prebuilt index                                                    | Search with no backend                                                             |
| Watchlists          | IndexedDB (via `idb-keyval`)                                                        | No accounts, no server-side personal data                                          |
| Hosting             | Cloudflare Pages, deployed with `wrangler pages deploy` from Actions                | Free, unlimited static requests, global CDN                                        |
| Tests               | pytest, Hypothesis, dbt tests, Vitest, Playwright, axe-core                         | See §8                                                                             |

Explicitly **not** used, with reasons, in the Phase 0 report §5 and §14: Polars, Pandera, D1,
PostgreSQL, FastAPI, Cloudflare Workers (MVP), Airflow/Dagster.

## 3. Data sources by job

The per-article API is the default daily source until the reconciliation study passes.

| Job                                                          | Source                                              | Why                                                                                                          |
| ------------------------------------------------------------ | --------------------------------------------------- | ------------------------------------------------------------------------------------------------------------ |
| Wikipedia-wide top-N and conditional tracked-title increment | Daily `pageviews-YYYYMMDD-user.bz2` dump            | One ~500 MB file covers every article in every wiki. Cost is flat in topic count; no per-article API traffic |
| Initial backfill of a tracked topic's history                | Per-article API (one request per title, full range) | Cheap per topic, no 500 GB download                                                                          |
| Historical top-1,000 leaderboards                            | Top API, with a gap ledger                          | 4,200 small requests; gaps retried, later filled from monthly dumps                                          |
| Gap repair and Wikipedia-wide history (Phase 3+)             | Monthly dumps                                       | Authoritative, complete, but ~3.9 GB/month                                                                   |
| Title resolution, redirects, page IDs, QIDs                  | MediaWiki Action API (50 titles/request)            | Batchable                                                                                                    |
| Entity identity, classification, cross-language titles       | Wikidata API + WDQS                                 | CC0, QID-keyed                                                                                               |

If the daily dump is late, the pipeline falls back to the per-article API for tracked topics only,
and marks the day `source=api_fallback`.

## 4. Medallion layers

| Layer   | Content                                                                                                                 | Format                                  | Mutability                                 | Retention                                                                                                                                             |
| ------- | ----------------------------------------------------------------------------------------------------------------------- | --------------------------------------- | ------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------- |
| Bronze | Raw API responses (NDJSON.gz with request metadata); filtered `en.wikipedia` dump extracts | NDJSON.gz, Parquet | Append-only, one object per run per source | API responses: forever (small). Dump extracts: rolling 30 days; older days are re-derivable from the immutable Wikimedia file (URL + checksum stored). Raw dump files are never stored |
| Silver  | Typed, deduplicated, normalized facts at source grain (title-day) and conformed dimensions (pages, entities, sitelinks) | Parquet, partitioned by `project/month` | Partition overwrite (idempotent)           | Forever                                                                                                                                               |
| Gold    | Topic-day metrics, rankings, breakout scores, peaks, category aggregates                                                | Parquet                                 | Full rebuild each run at MVP scale         | Forever (rebuildable)                                                                                                                                 |
| Ops     | Run manifests, request ledger, gap ledger, DQ results                                                                   | Parquet, one file per run               | Append-only                                | Forever                                                                                                                                               |
| Publish | JSON contracts under `/data/v1/`                                                                                        | JSON (gzip/brotli by CDN)               | Replaced each deploy                       | Current + Pages rollback history                                                                                                                      |

Key rules:

- **Idempotency.** Re-running any step for the same date range produces byte-identical silver/gold
  partitions (deterministic ordering, no wall-clock values inside data rows except `ingested_at`
  columns that are excluded from equality checks).
- **State is derived from data.** Watermarks come from `max(date)` per series in silver plus the gap
  ledger; there is no separate mutable state file to corrupt.
- **Missing ≠ zero.** Silver stores only observed values. Gold carries `views` as nullable and an
  explicit `observation_status` (`observed`, `zero_implied`, `missing`, `before_creation`).

## 5. Identity model

- **Topic** = one Wikidata QID (or a synthetic `T`-id for pages without a QID).
- A topic owns a **title set** per project: the current title, former titles (moves), and
  redirects with material traffic. Topic views = sum over the title set, per day.
- **Slug** is assigned once and stored; renames never change it. Old slugs redirect.
- Rankings always declare their **universe**: `tracked` (our N topics) or `wiki` (all articles in a
  project).

## 6. Scheduling

| Workflow        | Trigger                                                            | Work                                                                                                                                               |
| --------------- | ------------------------------------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------- |
| `daily.yml`     | cron 03:40, 06:40, 10:40, 16:40 UTC                                | No-op if today's partition is already published; otherwise ingest all missing days up to the latest available, transform, validate, export, deploy |
| `backfill.yml`  | manual (`workflow_dispatch`) with source, date range, topic filter | Resumable chunks that finish well under the 6 h job limit                                                                                          |
| `ci.yml`        | push / PR                                                          | Lint, type-check, unit + integration tests, dbt build on fixtures, web build, Playwright                                                           |
| `keepalive.yml` | monthly                                                            | Prevents GitHub from disabling scheduled workflows after 60 days of inactivity                                                                     |
| `monitor.yml`   | daily, after the last daily slot                                   | Fetches the published `freshness.json`; opens an issue if data is older than 48 h                                                                  |

A `concurrency` group guarantees a single writer to the lake.

## 7. Publish contract

`/data/v1/` (versioned; breaking changes go to `v2`):

- `meta/freshness.json` — latest complete date per dataset, run id, git sha, coverage stats
- `home.json` — every homepage module, precomputed
- `search/index.json` — MiniSearch index of tracked topics
- `topics/{slug}.json` — metadata, stats, compact daily series (`start` + integer array, `null` for missing)
- `rankings/{universe}/{category}.json`
- `leaderboards/{yyyy}/{mm}.json` — daily Wikipedia-wide leaderboards for the time machine
- `compare` is computed client-side from up to five topic files

JSON Schemas live in `schemas/`; Pydantic validates on export, generated TypeScript types are used
by the web app.

## 8. Quality strategy

- Unit: limiter, retry policy, title normalization, dump line parser, metric formulas (Hypothesis).
- Integration: recorded HTTP fixtures (no live calls in CI), dbt build on a fixture lake.
- Replay: run the pipeline twice over the same bronze and assert identical silver/gold hashes.
- Data quality gate (blocks publish): freshness, row-count deltas within bounds, uniqueness of
  grains, non-negative views, API-vs-dump reconciliation on a sample, no topic without a title set.
- Frontend: Vitest for formatting and chart transforms; Playwright for core journeys; axe-core
  accessibility checks; Lighthouse budget in CI.
- Benchmarks: daily run duration and peak memory recorded per run in the ops ledger.

## 9. Owner requirements and where they are met

Requirements A–D from the owner's Spec 01 approval (2026-12-24):

| Requirement                                                                                                                    | Mechanism                                                                                                                                              | Spec                      | Status                               |
| ------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------- | ------------------------------------ |
| A. Dump vs API consistency before adopting dumps                                                                               | Reconciliation study (agent, access, timezone, aggregation, redirects, page IDs) with documented discrepancies; dumps become primary only if it passes | 02 (Req. 9)               | Designed                             |
| B. Idempotent execution                                                                                                        | Content-addressed snapshots; unchanged lake publishes nothing; partition overwrite                                                                     | 01, 03                    | Snapshots done                       |
| B. Retries                                                                                                                     | GitHub client retries 429/5xx with `Retry-After`; Wikimedia client                                                                                     | 01, 02                    | GitHub done                          |
| B. Missing-date recovery, checkpointing, backfill                                                                              | Catch-up to latest available date; request log and gap ledger; resumable chunks                                                                        | 02                        | Designed                             |
| B. Freshness monitoring, failure notifications                                                                                 | `freshness.json`, monitor workflow, failed-run e-mail + auto-opened issue                                                                              | 05, 12                    | Designed                             |
| B. Structured logging                                                                                                          | JSON lines with `run_id`/`step`, secret redaction                                                                                                      | 01                        | Done                                 |
| B. Atomic publication, rollback, never overwrite valid data                                                                    | Draft → verify → commit snapshots; `snapshot rollback`; DQ gate before publish; Pages deployment history                                               | 01, 03, 12                | Snapshots done                       |
| C. Duplicates, missing observations, invalid counts, schema changes, broken relationships, renames/redirects, volume anomalies | dbt tests + Python checks in the DQ gate; Pydantic contracts on every upstream payload                                                                 | 02, 03                    | Designed (dbt test pattern in place) |
| C. Suspicious traffic, no silent removal                                                                                       | Flags with documented, reproducible rules; data never deleted                                                                                          | 04                        | Designed                             |
| D. Storage, run time, memory, file counts, deploy size, request volume, transfer                                               | `ops/runs` records per run + dbt models; CI build-size summary; benchmarks page                                                                        | 01 (+ counters in 02, 12) | Recording in place                   |
| E. Portfolio evidence                                                                                                          | Measured results only, in [docs/benchmarks/README.md](docs/benchmarks/README.md)                                                                       | all                       | Ongoing                              |

## 10. Scale triggers (when to change the design)

| Trigger                                                 | Change                                                                          |
| ------------------------------------------------------- | ------------------------------------------------------------------------------- |
| Site files approach 15,000 (Pages free limit is 20,000) | Move `/data/v1/topics/*` to R2 behind a custom domain; keep HTML on Pages       |
| Gold rebuild > 10 min                                   | Incremental dbt models with a 60-day lookback                                   |
| A snapshot would exceed 1,000 new assets (GitHub limit) | Compact small partitions (e.g. yearly files for old months) before publishing; publish refuses otherwise |
| Lake > 8 GB or GitHub Releases becomes unsuitable | Implement the R2 backend (needs owner approval; free tier 10 GB) |
| Need for arbitrary queries by third parties             | Publish Parquet snapshots; consider a Worker-backed API only then               |
