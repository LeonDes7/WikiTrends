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

From the repository root with dependencies installed:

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
```

See [Contributing](CONTRIBUTING.md) for hooks and the
[browser runbook](docs/runbooks/frontend.md) for builds and Playwright.

## Project references

- [Architecture](ARCHITECTURE.md), [sources](DATA_SOURCES.md) and [data dictionary](DATA_DICTIONARY.md)
- [Snapshot recovery](docs/runbooks/snapshots.md) and [storage lifecycle](docs/storage-lifecycle.md)
- [Roadmap](ROADMAP.md), [benchmarks](docs/benchmarks/README.md) and [engineering history](docs/archive/README.md)

## License

Code: [Apache-2.0](LICENSE). Published analytics data: CC0 where eligible
([DATA_LICENSE.md](DATA_LICENSE.md)). Source data: Wikimedia Foundation and Wikidata, CC0.
