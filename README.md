# WikiTrends (working title)

Open-source analytics for English Wikipedia pageviews: rankings, trends, topic history and
comparisons, built on free CC0 data from the Wikimedia Foundation.

v1 targets 1,000 tracked topics, 3 years of daily history, 14 categories and comparison of up to 3
topics.

> **Status:** foundation and ingestion are implemented and tested offline. Ingestion has not been
> validated against live Wikimedia services and no site is published. Not affiliated with the
> Wikimedia Foundation.

## How it works

A daily GitHub Actions pipeline downloads Wikimedia pageview data, builds a Parquet lakehouse with
DuckDB and dbt, checks data quality, precomputes every statistic, and publishes a static site to
Cloudflare Pages. Pipeline state is kept as versioned, deduplicated snapshots in GitHub Releases
with atomic publication and rollback. There is no backend server and no user accounts; running
costs are $0/month.

## Quick start

```bash
cd pipeline && uv sync && uv run pytest && uv run wikitrends --help
cd ../web && corepack enable && pnpm install && pnpm build
```

Full setup (WSL2 or Windows): [CONTRIBUTING.md](CONTRIBUTING.md).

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
