# Changelog

Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Versions follow
[Semantic Versioning](https://semver.org/) once a public release exists.

## [Unreleased]

### Added in Spec 08

- V2 weekly discovery from English Wikipedia's daily top lists, with explicit coverage,
  deduplication, title resolution, movement and streaks.
- Resumable 54-week backfill, isolated local `v2lake-` checkpoints and a minimum
  of 900 source articles per day for complete weeks.
- Four versioned [V2 schemas](schemas/v2/) with SHA-256 contract checks and an
  [offline verification and cutover handoff](docs/archive/specs/08-weekly-discovery-ingestion/handoff.md).

### Added in Spec 06, Phase 6A

- Unified daily refresh with full API-history restore and publication after validation.
- Methodology, About and 404 pages, static sitemap, metadata, cache rules and CSP hashes.
- Playwright desktop and mobile tests with axe accessibility scans on synthetic data.
- Manual workflow and launch checklist. Live backfill and deployment await Phase 6B approval.

### Added in Spec 05

- Static topic pages, tracked ranks, retained statistics and interactive UTC histories.
- URL-based comparisons for up to three topics with absolute and normalized views.
- ECharts 6.1.0 provides responsive canvas lines, tooltips and peak markers. The chart
  modules load separately from the dashboard and rankings.

### Added in Spec 04

- Static dashboard with four pageview leaderboards, global keyboard search, a searchable
  rankings table and 14 category pages. Filters, sort direction and page travel in the URL.
- Validated v1 data, UTC freshness, gap-aware sparklines and explicit unpublished and retry states.
- [Offline frontend preview](docs/runbooks/frontend.md) with generated data excluded from Git.

### Added in Spec 03

- API-only defaults, capped topic selection, primary-title retries and a 1,096-day backfill.
- Local dbt transform, read-only validation and versioned JSON export with stable slugs,
  calendar aggregates, tracked-topic rankings and a freshness indicator contract.
- [Synthetic benchmark](docs/benchmarks/spec-03-warehouse.md) and offline regression tests.

### Added — Spec 02

- Offline-tested Wikimedia connectors, resumable backfills, daily validation, gap reporting,
  monthly compaction and a manual reconciliation workflow. See the [runbook](docs/runbooks/ingestion.md).

- Use `snapshot publish --carry-forward` after partial restores. Repeat `--delete PATH` to
  omit specific unrestored keys. Local files always take precedence.

### Added — Spec 01 (project foundation)

- Monorepo layout: `pipeline/` (Python 3.12, uv), `warehouse/` (dbt-duckdb), `web/` (Astro,
  React, TypeScript, Tailwind), `config/`, `schemas/`, `docs/`.
- `wikitrends` CLI: `config show|validate`, `snapshot publish|list|restore|rollback|prune`,
  `status`, `version`; placeholders for later specs exit with code 64.
- Configuration from `config/pipeline.yaml`, `.env` and `WIKITRENDS_*` variables, validated with
  Pydantic; rate ceiling of 150 requests/minute; User-Agent contact required for Wikimedia calls.
- JSON-lines logging with run id, step and secret redaction.
- Working lake with validated keys and atomic writes.
- Versioned lake snapshots on GitHub Releases (local backend for development): content-addressed
  blobs with deduplication, atomic publish (draft → verify → commit), verified restore, rollback,
  retention policy with reference-safe garbage collection.
- Run metrics (duration, peak memory, counters) recorded as Parquet in `ops/runs/` and modeled in
  dbt (`stg_ops__runs`, `fct_ops__run_counters`).
- CI: ruff, mypy, pytest on Linux and Windows, dbt integration tests, web check/lint/format/test/
  build, actionlint, gitleaks. SHA-pinned actions, read-only default permissions, Dependabot.
- Documentation: storage lifecycle, snapshot runbook, benchmarks, contributing, security,
  data license, notice.
