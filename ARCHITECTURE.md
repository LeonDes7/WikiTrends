# Architecture

## Production V2

The [weekly pipeline](pipeline/src/wikitrends/weekly/) discovers articles from
English Wikipedia daily top lists and groups observations into Monday–Sunday
UTC weeks. [Coverage and ranking rules](METHODOLOGY.md#coverage-and-publication)
govern publication. Python computes the rankings and DuckDB checks them independently.

Scheduled GitHub Actions runs publish validated checkpoints to GitHub Releases.
The [publication workflow](docs/runbooks/automatic-publication.md) restores
the exact changed snapshot, verifies its manifest and partitions, and builds
the Astro site. Audience filtering and public movement calculations happen
during the build. Cloudflare Pages serves the static result. React handles
interactive tables and live lookup, with paced requests to Wikimedia and
Wikipedia. The deployed site requires no application server.

### V2.1 data lineage

```text
Wikimedia APIs
  → Bronze daily compressed JSON
  → Silver normalized observations (Parquet + compressed JSON)
  → Gold weekly rankings (Parquet + JSON metadata and board exports)
  → quality and integrity gates → immutable GitHub Releases (v2lake-*)
  → verified restore → Astro audience filtering and public reranking
  → public_reconcile.py + asset budgets → Cloudflare Pages
    /weekly/   /article/   /weekly/health/   /data/v2/
```

### Checkpoint lifecycle

```text
Weekly run
  ├─ Board change → stage optional ledger → publish verified checkpoint
  │                                      → measure reuse against parent
  ├─ Completed publication → required handoff → scheduled deployment gate
  └─ Final reporting attempt → optional private Actions artifact

Restored boards + optional ledger → allowlisted health JSON → static health page
```

- **Critical** · `ops/handoff/<run_id>.json` contains only `run_id`, `git_sha`,
  `snapshot_id`, `reason` and `weeks_published`. A missing or mismatched
  handoff blocks automatic deployment. The optional report cannot replace it.
- **Checkpoint** · The [rolling ledger](pipeline/src/wikitrends/weekly/telemetry.py)
  at `ops/telemetry_ledger.json` retains up to 52 weeks, 200
  entries and 256 KiB. Entries track run ID and time, publication status,
  published, revised and withheld weeks, records, retained-day coverage,
  missing and recovered dates, requests, retries, checks, warnings and elapsed
  stages so far. Only board publications or revisions add history. A mandatory
  timeout checkpoint preserves a run with committed boards as `partial`.
  Older entries may lack status.
- **Private** · The [run report](pipeline/src/wikitrends/weekly/backfill.py)
  at `ops/runs/<run_id>.json` adds per-client counts, HTTP 429/5xx,
  backoffs, recoveries, day outcomes, committed weeks, bytes, duration, memory
  and final pipeline status. HTTP counters exist during collection but the
  ledger omits them. Reuse is measured after publication for the last changed
  checkpoint with a parent. Data matches exclude the ledger. Actions retains
  the optional artifact for 90 days and separately records the final job result.
- **Public** · The [health export](web/src/lib/weeklyHealth.ts)
  at `/data/v2/meta/health.json` v1 computes coverage over published
  weeks and counts filtered records. It exposes aggregate checks, warnings,
  retries, selected timings and at most 52 recent checkpoint rows (UTC time,
  status and retries). Run IDs,
  raw warning text and private reports stay out. HTTP status counts, job success
  and reuse remain null. The [runbook](docs/runbooks/automatic-publication.md#read-pipeline-health)
  explains `ledger_and_snapshot`, `snapshot_only` and `ledger_degraded`.

### Data quality and contract strategy

| Boundary | Decision |
| --- | --- |
| Upstream contracts | Reject incompatible required fields. Extra additive fields are non-blocking across clients. |
| Restore and staging | Verify manifest identity, blob sizes and hashes. `verify()` rejects invalid schemas, inconsistent ranks and Parquet/JSON mismatches. |
| Weekly `gate()` | Block inconsistent dates, coverage and volume anomalies. Explicit gaps in permitted 5/7 or 6/7 boards remain visible. Production requires complete new and revised weeks. |
| Deployment | Block handoff identity mismatches, failed post-build `public_reconcile.py` checks and asset budget violations before upload. |
| Operations | Reporting and telemetry degradation and the 45-day inactivity warning are non-blocking. |

### Architectural trade-offs

Weekly partitions fit a single runner. Python coordinates collection, DuckDB
SQL checks rankings, and Parquet supports offline replay. GitHub Actions
schedules batches and Cloudflare Pages serves static output within a **$0/month
target**. Actual charges require billing evidence. Kafka would suit streaming,
Airflow complex dependencies, Spark distributed computation and Snowflake a
shared warehouse. V2 keeps its small transformation graph in Python and SQL.
V1 retains dbt for regression and recovery.

Static health reports published history. The browser can flag a publication
older than eight days, but cannot independently detect an active outage.
Cross-language mean-rank rounding agreed for all 28 weekly remainder cases.
The [1.125 counterexample](docs/benchmarks/v2-reliability-benchmarks.md#weekly-rounding)
requires eight observations, outside the weekly contract.

## Legacy reference

The following numbered reference retains the V1 design for recovery and
contract history. V2 uses the weekly layout in section 4 and replay rules
in section 8. The [roadmap](ROADMAP.md) records outstanding work.

## 1. Summary

A static-first batch system. A Python pipeline pulls Wikimedia pageview data daily, builds Parquet
tables with DuckDB and dbt, and exports JSON that a static Astro site serves from Cloudflare Pages.
No server, no database at request time, no accounts. Visitors never cause a Wikimedia request.

v1: 1,000 English Wikipedia topics, 3 years of history, 14 categories, comparison of up to 3.

```mermaid
flowchart LR
  A[Per-article + top APIs<br/>Action API, Wikidata] --> I[ingest] --> B[(bronze)]
  B --> T[dbt-duckdb] --> S[(silver)] --> G[(gold)]
  G --> Q{quality gate}
  Q -- pass --> E[JSON export] --> W[Astro build] --> P[Cloudflare Pages]
  Q -- fail --> K[keep last good export]
  B & S & G <--> L[(GitHub Releases snapshots)]
```

## 2. Components

| Concern            | Choice                                                                                                              |
| ------------------ | ------------------------------------------------------------------------------------------------------------------- |
| Pipeline           | Python 3.12, `uv`, `httpx` with own rate limiting, Pydantic contracts                                               |
| Transformations    | DuckDB, dbt-duckdb, Parquet                                                                                         |
| State between runs | Versioned snapshots in GitHub Releases (R2-ready interface), [docs/storage-lifecycle.md](docs/storage-lifecycle.md) |
| Orchestration      | `wikitrends` CLI run by GitHub Actions                                                                              |
| Frontend           | Astro, React islands, TypeScript, Tailwind; ECharts for charts                                                      |
| Hosting            | Cloudflare Pages, `*.pages.dev`                                                                                     |
| Tests              | pytest, Hypothesis, dbt tests, Vitest, Playwright, axe-core                                                         |

Spec 04 uses TypeScript for local search, sorting and pagination, with inline SVG for sparklines.
Spec 05 builds topic URLs and titles from the public index when present. The topic and comparison
islands fetch local v1 files and load modular ECharts and its canvas engine only for populated charts.
The comparison URL carries up to three slugs, range, grain and mode. Each normalized series uses
its own visible peak. Summary tables keep raw counts. No public index is needed to build the
query fallback or comparison page.

## 3. Data sources

| Job                                         | Source in v1                                                              |
| ------------------------------------------- | ------------------------------------------------------------------------- |
| Backfill and daily views for tracked topics | Per-article API (`user`, all-access)                                      |
| Titles, redirects, QIDs                     | MediaWiki Action API                                                      |
| Categories and seeding                      | Wikidata API and WDQS                                                     |
| Top lists                                   | Top API (optional; not used for v1 rankings)                              |
| Daily dumps                                 | **Disabled in v1** (`ingest.use_dumps: false`, applied by Spec 03 task 1) |

The dump code and reconciliation tooling from Spec 02 are kept. Dumps may become a source only
after the study passes its pre-registered criteria (`config/source_decision.yaml`); building
silver from dump extracts is V2 work. The default daily run skips dump probes, downloads and aggregate comparisons.

Wikimedia API hosts share one rate limiter. A date is complete only when at least 95 % of tracked
primary titles have a value; otherwise it is retried later.

## 4. Layers

| Layer  | Content                                                    | Mutability                     |
| ------ | ---------------------------------------------------------- | ------------------------------ |
| Bronze | Raw API responses with request metadata                    | Append, monthly compaction     |
| Silver | One observed value per title and day                       | Full rebuild                   |
| Gold   | Topic-day views, weekly/monthly sums, statistics, rankings | Full rebuild                   |
| Export | `.export/data/v1/` JSON (Spec 03)                          | Replaced only after validation |

Missing is not zero: silver holds observed values only and gold uses null.

### V2 weekly analytics (Spec 09, owner decisions D9-1 to D9-3)

Each `v2lake-` snapshot partitions analytics by the UTC Monday that starts a week.
This keeps a leaderboard revision and its input observations together. DuckDB writes
Zstandard-compressed Parquet alongside the existing JSON files in the same checkpoint.

| Path in snapshot | Grain | Physical order |
| --- | --- | --- |
| `silver/v2_observations/<monday>.parquet` | One cleaned observation per day and title, including exclusions | `date, title_key` |
| `gold/v2_weeks/<monday>.parquet` | One leaderboard row per published week and article | `rank` |

Silver JSON.gz retains source provenance. Gold JSON holds week metadata and the
exported board holds leaderboard rows. Only JSON goes into `export/`. Restores check
the stored partitions against these records before using them. The V2 SQL reference
runs in DuckDB inside `pipeline/` and independently checks the Python ranker.
This departs from Spec 07's dbt plan and leaves the V1 warehouse unchanged.

## 5. Identity

A topic is a Wikidata QID with a stable slug. Its views are the sum over its primary title and
manually listed former titles. Redirect traffic is not added in v1 and this is disclosed.
Rankings are **among tracked topics** and say so.

## 6. Scheduling

Workflows are manual (`workflow_dispatch`); cron triggers stay commented out until the owner
approves automation (Spec 06). One concurrency group keeps a single writer to the lake.

The unified `wikitrends run` restores API batches and compacted months alongside seeds,
index, state and ops into an isolated lake for the release backend. Local runs copy the
working lake. The unified path defers ingestion checkpoints, requires a completed date,
builds and validates the warehouse and stages the JSON export. It publishes only validated
release snapshots, carrying forward unrestored files and applying compaction deletions.
Local runs promote the working layers and export with rollback on rename failures.
The manual workflow checks freshness before the separately gated Pages build and upload.

The static build hashes Astro inline scripts into the output CSP and generates canonical
metadata and a sitemap. Browser checks apply that CSP to local preview documents.
Playwright exercises desktop and mobile flows. Axe checks WCAG A and AA rules on seven routes.

## 7. Quality

Offline tests with synthetic fakes; dbt tests for grains; a gate on freshness, row and topic
counts, and integrity; a failed gate keeps the previous export and snapshot.

## 8. Owner requirements

| Requirement                                                           | Where                                                     |
| --------------------------------------------------------------------- | --------------------------------------------------------- |
| Source consistency before adopting dumps                              | Spec 02 study; not needed while dumps are disabled        |
| Idempotency, retries, recovery, atomic publication, rollback, logging | Specs 01-02 (done)                                        |
| Data quality checks                                                   | Specs 02-03                                               |
| Freshness and failure notification                                    | Specs 03, 06                                              |
| Measured metrics                                                      | `ops/runs`, [docs/benchmarks/](docs/benchmarks/README.md) |

For V2 replay, hash the exact Parquet bytes and the canonical JSON rebuilt from
identical bronze inputs. Omit only build-generated timestamps and run identifiers
from JSON comparisons. Preserve source run IDs, ranking and movement values.

## 9. When to revisit

| Trigger                                          | Change                                                       |
| ------------------------------------------------ | ------------------------------------------------------------ |
| Full rebuild over 10 minutes                     | Incremental dbt models                                       |
| Snapshot near 1,000 new assets or lake over 8 GB | Compact further or implement the R2 backend (owner approval) |
| Site near 15,000 files                           | Move topic JSON off Pages                                    |
