# WikiTrends

[![WikiTrends owl and two pageview curves](docs/images/wikitrends-banner.svg)](https://wikitrends.pages.dev/weekly/)

[![CI on main](https://github.com/LeonDes7/WikiTrends/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/LeonDes7/WikiTrends/actions/workflows/ci.yml)
[![License Apache 2.0](https://img.shields.io/badge/License-Apache_2.0-9755ba)](LICENSE)

**What caught Wikipedia readers’ attention this week?** Explore the weekly leaderboard,
follow an article’s rise and fall, or compare readership across three topics.

[**Weekly rankings**](https://wikitrends.pages.dev/weekly/) · [Find an article](https://wikitrends.pages.dev/article/) · [Compare articles](https://wikitrends.pages.dev/article/?compare=1) · [Pipeline Health](https://wikitrends.pages.dev/weekly/health/) · [How it works](https://wikitrends.pages.dev/about/)

[![Weekly rankings for December 21–27, 2026, with the most viewed article, biggest riser and sortable leaderboard](docs/images/weekly-rankings.png)](https://wikitrends.pages.dev/weekly/)

## Explore the data

| View | What you can do |
| --- | --- |
| Weekly rankings | Browse 54 weeks of English Wikipedia history, with up to 1,000 eligible articles per week. Filter by rank changes, new entries and returning articles. |
| Article trends | Look up articles beyond the leaderboard. Explore seven days to three years of pageviews and find the peak day, week or month. |
| Compare | Plot up to three articles on one chart. Share a link with the selected titles, time range and scale. |

**Try it** — [Compare Minecraft and Roblox over 30 days](https://wikitrends.pages.dev/article/?compare=1&titles=Minecraft%7CRoblox&range=30d&mode=absolute).
Start with **Absolute** to see which article drew more views. Switch to **Normalized**
to see whether interest rose at the same time. Each article’s own positive peak becomes 100.

### Why a ranking and a chart can show different totals

The leaderboard sums views on days an article appeared in Wikimedia’s daily
Top 1,000. If an article appeared only on Monday and Thursday, its weekly ranking
counts those two days. Its article chart can include views from all seven days.

A **complete week** means all seven daily lists were available. An **incomplete week**
has five or six lists. Open **Data details** to see the missing dates. Missing
observations appear as gaps. Pageviews count page loads, including repeat visits.

[Read the ranking methodology](METHODOLOGY.md) · [Inspect the weekly JSON index](https://wikitrends.pages.dev/data/v2/meta/weeks.json)

## Architecture

![Python](https://img.shields.io/badge/Python-356890?style=flat&logo=python&logoColor=white)
![DuckDB](https://img.shields.io/badge/DuckDB-514075?style=flat&logo=duckdb&logoColor=white)
![Parquet](https://img.shields.io/badge/Parquet-514075?style=flat)
![Astro](https://img.shields.io/badge/Astro-66369b?style=flat&logo=astro&logoColor=white)
![React](https://img.shields.io/badge/React-185b76?style=flat&logo=react&logoColor=white)
![TypeScript](https://img.shields.io/badge/TypeScript-275ea0?style=flat&logo=typescript&logoColor=white)
![Cloudflare Pages](https://img.shields.io/badge/Cloudflare_Pages-a14417?style=flat&logo=cloudflarepages&logoColor=white)

WikiTrends combines scheduled batch processing with on-demand article lookups.
Cloudflare Pages serves the prebuilt rankings. The browser handles sorting,
filtering and pagination locally. No always-running application server is required.

```mermaid
flowchart TD
    A[Wikimedia daily Top 1000] --> B[Python ingestion and validation]
    B --> C[Clean observations and rank articles]
    C --> D[DuckDB writes Parquet]
    C --> E[Python exports weekly JSON]
    D --> F[Verified snapshots on GitHub Releases]
    E --> F
    F --> G[Astro build and audience filtering]
    G --> L[Public JSON reconciliation and asset budgets]
    L --> H[Cloudflare Pages]
    H --> I[React dashboard]
    I <-->|Search and article pageviews| J[Wikimedia APIs]
    I <-->|Article cache| K[IndexedDB]
```

### Inside the data lake

| Layer | What a record represents | Format |
| --- | --- | --- |
| Bronze | A daily API response, including rejected responses for inspection | Gzip-compressed JSON |
| Silver | An article’s appearance on one daily list | Parquet and compressed JSON |
| Gold | An article’s rank, observed views and movement for one week | Parquet with JSON week metadata |
| Export | A weekly leaderboard or the archive index | JSON |

[Python calculates the rankings](pipeline/src/wikitrends/weekly/rank.py).
[DuckDB writes Zstandard-compressed Parquet](pipeline/src/wikitrends/weekly/parquet.py)
and [Python serializes the same records to JSON](pipeline/src/wikitrends/weekly/publish.py).
[Verification checks](pipeline/src/wikitrends/weekly/verify.py) compare the two representations.

Each [V2 release](https://github.com/LeonDes7/WikiTrends/releases) has a
`v2lake-` tag and a manifest mapping file paths to SHA-256 hashes and storage locations.
Snapshots can reuse unchanged files from earlier releases. See the
[recovery guide](docs/runbooks/snapshots.md) before removing older releases.

### Production measurements

The [offline metrics CLI](docs/benchmarks/v2-offline-metrics.md)
(`python -m wikitrends.metrics_report`) reads cached manifests and verified blobs.
The **2026-12-29** measurement covers **one** release transition, from
`v2lake-20261226T033419Z-30be1b` to `v2lake-20261228T215942Z-b69aa7`.
Volumes count the child once. The layers describe overlapping observations.

| Measure | Evidence |
| --- | --- |
| Bronze and Silver | 381,952 daily Top-list article observations in 382 stored lists, yielding 381,951 Silver rows across 55 weekly partitions |
| Gold | 54,000 ranking rows across 54 weekly Parquet partitions before audience filtering |
| Article identity | 16,112 distinct resolved Gold `page_id` values across 54,000 rows, collapsing aliases and excluding 15 null IDs |
| Daily coverage | 382/385 days (99.2208%), 3 missing across 55 raw calendar weeks. Gold retains 54 weeks. The child recovered 2026-04-26. |
| Incremental reuse | 39,690,368/41,099,203 child bytes (96.5721%) and 640/659 files reused. 1,408,835 new blob bytes, excluding manifest and transfer overhead. |
| Wikimedia requests | 758 counted across two operations, comprising 394 Top attempts (including 8 retries) and 364 resolution requests. Browser traffic excluded. |

### V2.1 reliability

The [checkpoint ledger](ARCHITECTURE.md#checkpoint-lifecycle) combines telemetry
and quality checks. Optional reporting failures leave the deployment handoff
independent. Cross-client schema checks detect incompatible upstream changes.
Before upload, the build reconciles public JSON after audience filtering and
enforces asset budgets. The static `/weekly/health/` page shows publication age,
coverage and available history. See the [operations guide](docs/runbooks/automatic-publication.md)
and [nine offline fault scenarios](docs/benchmarks/v2-reliability-benchmarks.md).

### Synthetic storage benchmark

In a [local storage benchmark](docs/benchmarks/README.md), changing 10 of 200 files
(1 MiB each) reduced the data written by **95%**. The snapshot reused the other 190 files.

| Operation | Data written | Elapsed time |
| --- | ---: | ---: |
| First publish | 200 MiB | 3.08 s |
| Incremental publish | 10 MiB | 0.43 s |

Restoring and verifying the full snapshot took 1.46 s. These measurements used
synthetic files on a local SSD and exclude network transfer to GitHub Releases.

### Inside the browser

The [Astro build](web/src/lib/weeklySnapshot.ts) applies audience rules and
recalculates public ranks, movement and streaks. React handles interactions,
and Apache ECharts loads when a chart is needed. The [article lookup](web/src/lib/lookup.ts)
sends searches and article requests directly to Wikimedia. The browser caches
up to 20 article datasets for 24 hours in IndexedDB.

## Automatic publication

GitHub Actions schedules ingestion on **Monday, Tuesday and Thursday at 12:00 UTC**.
The daily **14:00 UTC** monitor checks snapshot freshness.

1. Restore the previous snapshot and collect missing daily lists.
2. Check the next week and revisit one incomplete historical week per scheduled run.
   Keep partially recovered days for the next attempt.
3. Validate complete new or revised rankings before publishing them to Cloudflare Pages.
   Unchanged data skips deployment. Failed validation leaves the existing site online.

Pull requests run Python checks on Linux and Windows, frontend checks, dbt tests,
an ingestion dry run, workflow and secret checks, and desktop and mobile browser tests.

[View workflow runs](https://github.com/LeonDes7/WikiTrends/actions) · [Publication and rollback guide](docs/runbooks/automatic-publication.md)

## Repository guide

| Path | Start here for |
| --- | --- |
| [pipeline/](pipeline/) | Python ingestion, ranking, validation and snapshot storage |
| [web/](web/) | Astro pages, React components, TypeScript and chart rendering |
| [config/](config/) and [schemas/](schemas/) | Pipeline settings and data contracts |
| [.github/workflows/](.github/workflows/) | CI, scheduled jobs and deployment |
| [docs/](docs/) | Runbooks, engineering decisions and benchmarks |

## Local development

Install Python 3.12 with uv, Node 24 and Corepack. From the repository root:

```sh
cd pipeline
uv sync --locked
cd ../web
corepack pnpm install --frozen-lockfile
```

Follow the [V2 preview instructions](docs/runbooks/frontend.md) to build and
browse synthetic weekly data locally. Without the V2 flag, Astro builds the
legacy rollback site.

## Offline verification

The V2.1 offline checkpoint passed **387 Python tests** (1 live test
deselected) and **139 Vitest tests** across 16 files. Browser checks run
separately.

From the repository root with dependencies installed:

```sh
cd pipeline
uv run --offline ruff check src tests benchmarks
uv run --offline ruff format --check src tests benchmarks
uv run --offline mypy
uv run --offline pytest -m "not live" --tb=short
cd ../web
corepack pnpm check
corepack pnpm lint
corepack pnpm format:check
corepack pnpm test
```

See [Contributing](CONTRIBUTING.md) for hooks and the
[browser runbook](docs/runbooks/frontend.md) for builds and Playwright.

## Project references

- [Architecture](ARCHITECTURE.md), [sources](DATA_SOURCES.md) and [data dictionary](DATA_DICTIONARY.md)
- [Snapshot recovery](docs/runbooks/snapshots.md) and [storage lifecycle](docs/storage-lifecycle.md)
- [Roadmap](ROADMAP.md), [benchmarks](docs/benchmarks/README.md) and [engineering history](docs/archive/README.md)

## License

WikiTrends is independent of the Wikimedia Foundation.

Code: [Apache-2.0](LICENSE). Published analytics data: CC0 where eligible
([DATA_LICENSE.md](DATA_LICENSE.md)). Source data: Wikimedia Foundation and Wikidata, CC0.
