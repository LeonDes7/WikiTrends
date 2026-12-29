# Engineering Conventions

Applies to all contributors and AI assistants. Architecture decisions are in `ARCHITECTURE.md`;
change that file (with a short rationale) before changing the architecture in code.

## Repository layout

| Path | Contents |
|---|---|
| `pipeline/` | Python package `wikitrends` (ingestion, orchestration CLI, export) |
| `warehouse/` | V1 dbt models and regression tests |
| `schemas/` | JSON Schemas for published data contracts |
| `web/` | Astro + React + TypeScript site |
| `config/` | Versioned configuration (topics, categories, exclusions, pipeline settings) |
| `docs/` | Guidelines, diagrams, runbooks, benchmarks, ADRs |
| [docs/specs/](../specs/) | Active specifications. Completed records live in [the archive](../archive/specs/). |
| `research/` | Phase 0 scripts and evidence; not production code |

## Python

- Python 3.12, managed with `uv` (`uv sync`, `uv run`). Lockfile committed.
- `ruff` (lint + format), `mypy --strict` on `src/`. Type hints everywhere.
- Pydantic v2 for external payloads and export contracts. No untyped dicts across module boundaries.
- `httpx` for HTTP. All Wikimedia traffic goes through `wikitrends.http.client` — never call
  `httpx` directly elsewhere.
- Structured JSON logs (`structlog` or stdlib `logging` with a JSON formatter); every log line has
  `run_id` and `step`.
- Pure functions for metric math; I/O at the edges.
- Configuration via `config/pipeline.yaml` + environment variables (`WIKITRENDS_*`); no constants
  buried in code for thresholds or rates.

## SQL / dbt

- Layers: `staging` (silver, 1:1 with sources, typed and deduplicated) → `intermediate` →
  `marts` (gold). Prefixes: `stg_`, `int_`, `dim_`, `fct_`, `agg_`.
- Every model has a documented grain and a uniqueness test on it.
- Lowercase SQL keywords, CTEs over subqueries, explicit column lists in marts.
- Thresholds come from dbt vars mirrored from `config/pipeline.yaml`.

## TypeScript / web

- Strict TypeScript. Types for data come from generated `schemas/` types, not hand-written copies.
- Astro pages for routes; React islands only where interactivity is required.
- Tailwind with design tokens defined once; no inline color literals.
- ECharts imported modularly (tree-shaking). Formatting helpers (numbers, percents, dates) in one
  module with tests.
- Accessibility is part of "done": semantic tables, labelled controls, keyboard paths, axe clean.

## Testing

| Level | Tool | Rule |
|---|---|---|
| Unit | pytest, Hypothesis, Vitest | Every formula, parser and policy (retry, limiter) |
| Integration | pytest with local fakes and recorded HTTP fixtures | **No live network in CI** |
| Data | dbt tests + dbt unit tests | Grain uniqueness, not-null keys, accepted values, ranges |
| Replay | pytest | Same bronze in → identical silver/gold content hashes out |
| E2E | Playwright + axe-core | Core journeys on a built site with fixture data |
| Performance | Benchmarks recorded to `docs/benchmarks/` and the run ledger | Track run time and memory |

Live-network tests exist only as opt-in smoke tests (`pytest -m live`), never in default CI.

## Git and CI

- Conventional Commits (`feat:`, `fix:`, `docs:`, `chore:`, `test:`, `refactor:`).
- `main` is always deployable; PRs require green CI.
- CI runs: ruff, mypy, pytest, dbt build on fixtures, web typecheck/lint/test/build, Playwright.
- Update `CHANGELOG.md` for user-visible changes.

## Definition of done for a task

1. Code + tests pass locally and in CI.
2. Docs updated (data dictionary, methodology, or architecture if affected).
3. No secrets, no fabricated data, no new dependency without a stated purpose.
