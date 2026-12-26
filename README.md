# WikiTrends

Explore [weekly English Wikipedia rankings](https://wikitrends.pages.dev/weekly/),
look up articles and compare pageviews. The archive covers 54 weeks with up to
1,000 eligible articles per week. Missing observations appear as gaps.
WikiTrends is independent of the Wikimedia Foundation.

## Automatic publication

GitHub Actions runs V2 ingestion on Monday, Tuesday and Thursday at 12:00 UTC.
When a successful scheduled run on main publishes new or revised data, the
deployment workflow verifies the snapshot, rankings and audience exclusions.
It skips unchanged data and keeps the current site online if validation fails.
The daily 14:00 UTC monitor checks snapshot freshness.

See the [publication runbook](docs/runbooks/automatic-publication.md) for the
activation switches, verification steps, manual deployment and rollback.

## Architecture

```mermaid
flowchart LR
  A[Wikimedia APIs] --> B[Python ingestion]
  B --> C[Python rankings and DuckDB checks]
  C --> D[Validated Parquet]
  D --> E[Versioned JSON]
  E --> F[Astro and React]
  F --> G[Static Cloudflare Pages]
  D --> H[GitHub Releases snapshots]
  H --> B
```

The batch pipeline computes every ranking before the site builds. The browser searches
Wikipedia, requests article pageviews from Wikimedia and loads ECharts on demand.
There is no request-time WikiTrends backend, tracking or sign-in.
The hosting budget target is $0 per month. See [methodology](METHODOLOGY.md) and
[measured benchmarks](docs/benchmarks/README.md).

## Local development

Use Python 3.12 with uv and Node 24 with Corepack. Install the locked dependencies once.
The Playwright suite needs Chromium or an installed Chrome on Windows.

```sh
cd pipeline
uv sync --locked
cd ../web
corepack pnpm install --frozen-lockfile
corepack pnpm dev
```

A clean build provides navigation and the unpublished state. Follow the
[synthetic preview runbook](docs/runbooks/frontend.md) to populate the tables and charts.

## Offline verification

With dependencies available, start in the repository root. The default Python suite
excludes live tests. Run the browser suite only with the synthetic build described
in the runbook.

```sh
cd pipeline
uv run --offline ruff check src tests
uv run --offline ruff format --check src tests
uv run --offline mypy
uv run --offline pytest
cd ../web
corepack pnpm check
corepack pnpm lint
corepack pnpm format:check
corepack pnpm test
corepack pnpm build
```

## Documentation

| Document                                                         | Purpose                                                     |
| ---------------------------------------------------------------- | ----------------------------------------------------------- |
| [ARCHITECTURE.md](ARCHITECTURE.md)                               | System design, technology choices, how requirements are met |
| [DATA_SOURCES.md](DATA_SOURCES.md)                               | Verified behavior and limits of each Wikimedia source       |
| [docs/storage-lifecycle.md](docs/storage-lifecycle.md)           | Snapshots, retention, recovery, R2 migration path           |
| [docs/benchmarks/README.md](docs/benchmarks/README.md)           | Measured performance results                                |
| [DATA_DICTIONARY.md](DATA_DICTIONARY.md)                         | Datasets and columns                                        |
| [ROADMAP.md](ROADMAP.md)                                         | Phases, spec catalog, MVP schedule                          |
| [docs/phase-0/PHASE_0_REPORT.md](docs/phase-0/PHASE_0_REPORT.md) | Feasibility research, alternatives, costs, risks, decisions |
| [AGENTS.md](AGENTS.md)                                           | Guide for contributors and AI coding assistants             |
| [.kiro/specs/](.kiro/specs/)                                     | Feature specs: requirements, design, tasks                  |

## License

Code: [Apache-2.0](LICENSE). Published analytics data: CC0 where eligible
([DATA_LICENSE.md](DATA_LICENSE.md)). Source data: Wikimedia Foundation and Wikidata, CC0.
