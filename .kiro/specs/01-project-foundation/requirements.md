# Spec 01 — Project Foundation: Requirements

## Introduction

Create the repository skeleton, tooling, CI, configuration, logging, run metrics and the storage
layer (working lake + versioned snapshots) that every other spec builds on. No Wikimedia ingestion
and no product features in this spec.

Owner decisions applied (2026-12-24): snapshots in GitHub Releases with an easy path to R2;
`*.pages.dev` only; Apache-2.0 code / CC0 data; User-Agent contact = public repo URL, configurable
by environment; Python 3.12, uv, WSL2 preferred with Windows compatibility; repo `wikitrends`.

Dependencies: none. Blocks: all other specs.

## Requirement 1 — Monorepo layout and documents

**User story:** As a contributor, I want a predictable layout and the standard project documents, so
that I can orient myself immediately.

1. THE repository SHALL contain `pipeline/`, `warehouse/`, `schemas/`, `web/`, `config/`, `docs/`
   and `.github/workflows/`.
2. THE repository SHALL include `LICENSE` (Apache-2.0), `NOTICE`, `DATA_LICENSE.md` (CC0 for
   eligible published data plus third-party attribution), `CONTRIBUTING.md`, `SECURITY.md`,
   `CHANGELOG.md`, `DEPLOYMENT.md`, `DATA_DICTIONARY.md` and `METHODOLOGY.md`. Documents whose
   content belongs to later specs SHALL say so explicitly rather than contain placeholder content.
3. THE `.gitignore` SHALL exclude local lake data, snapshots, caches, `.env`, build output and dbt
   targets.

## Requirement 2 — Reproducible environments

1. WHEN a developer runs `uv sync` in `pipeline/` THE system SHALL install a locked Python 3.12
   environment including dbt-duckdb.
2. WHEN a developer runs `pnpm install` in `web/` THE system SHALL install locked Node dependencies.
3. Python, Node and pnpm versions SHALL be pinned in repository files.
4. Setup SHALL work in WSL2/Linux and natively on Windows without Make or Bash.

## Requirement 3 — Quality gates

1. WHEN a push or pull request occurs THE CI SHALL run ruff (lint + format check), mypy strict,
   pytest with coverage, the dbt integration test, web typecheck/lint/format/test/build, workflow
   linting and secret scanning.
2. Python tests SHALL run on Linux and Windows in CI.
3. CI SHALL NOT call Wikimedia or GitHub APIs (tests use fakes).
4. Third-party GitHub Actions SHALL be pinned to commit SHAs; workflows SHALL default to read-only
   `contents` permission.
5. The repository SHALL provide pre-commit hooks for formatting, linting and secret scanning, and a
   Dependabot configuration for Actions, Python and npm dependencies.

## Requirement 4 — Configuration

1. THE pipeline SHALL load settings from `config/pipeline.yaml`, overridable by `WIKITRENDS_*`
   environment variables (nested keys with `__`).
2. Settings SHALL be validated by Pydantic at startup; IF invalid THEN the CLI SHALL exit with the
   configuration exit code and name the invalid key.
3. THE User-Agent contact SHALL be configurable by environment and SHALL be an `https://` URL or an
   email address; IF missing THEN commands that contact Wikimedia SHALL refuse to run.
4. The User-Agent SHALL follow `WikiTrends/<version> (<contact>) <library>/<version>`.
5. Secrets (GitHub token, future R2 keys) SHALL come only from environment variables and SHALL
   never be printed by `config show`.
6. THE HTTP rate setting SHALL be rejected above the hard ceiling of 150 requests/minute.

## Requirement 5 — Structured logging and run identity

1. Every CLI command SHALL create a `run_id` (`YYYYMMDDTHHMMSSZ-<6 hex>`) and include it in every
   log line.
2. Logs SHALL be JSON lines with `ts`, `level`, `run_id`, `step`, `event` and context fields.
3. The logger SHALL redact values of secret-like keys and any configured secret value appearing in
   messages.

## Requirement 6 — Working lake

**User story:** As a developer, I want a local working lake with safe writes, so that interrupted
runs never leave half-written files.

1. THE working lake SHALL be a local directory addressed by POSIX-style relative keys.
2. Keys SHALL be validated; absolute paths, `..` segments, backslashes and empty segments SHALL be
   rejected.
3. Writes SHALL be atomic (write to a temporary file in the same directory, flush, then rename).
4. THE lake SHALL support `write_bytes`, `write_file`, `read_bytes`, `exists`, `iter_keys(prefix)`
   and `path(key)`.

## Requirement 7 — Versioned snapshots

**User story:** As the maintainer, I want each validated pipeline output stored as an immutable,
versioned snapshot, so that I can restore or roll back at any time and never lose a valid dataset.

1. THE snapshot store SHALL use a backend interface with two implementations: GitHub Releases and a
   local directory backend with the same semantics (used for development and tests). The interface
   SHALL be small enough that an R2 backend needs no changes to callers.
2. A snapshot SHALL consist of a `manifest.json` (schema version, snapshot id, created time, run id,
   git sha, parent id, and every file's path, size, SHA-256 and storage location) plus content
   assets named by SHA-256.
3. Publishing SHALL be atomic: create a draft, upload assets, verify every asset against the
   manifest, then publish and move the "latest valid" pointer in one final step.
4. IF any step before the final step fails THEN the previous latest valid snapshot SHALL remain the
   latest, and the failed draft SHALL be left for inspection and later cleanup.
5. Files unchanged since the parent snapshot SHALL NOT be uploaded again; the manifest SHALL point
   to the snapshot that already stores them.
6. Restore SHALL download a snapshot (latest or by id, optionally filtered by key prefix), verify
   every file's SHA-256, write atomically, and skip local files that already match.
7. Rollback SHALL make an earlier valid snapshot the latest and mark newer snapshots `revoked`.
8. Files larger than the backend's per-asset limit (GitHub: under 2 GiB) and snapshots with more
   than the asset-count limit (GitHub: 1,000) SHALL be rejected before any upload begins.
9. Manifest paths SHALL be validated with the working-lake key rules before restoring.

## Requirement 8 — Retention and lifecycle

1. THE retention policy SHALL be configurable and by default keep: every valid snapshot from the
   last 14 days; the newest valid snapshot of each of the last 12 months; the newest valid snapshot
   of every year; and always at least the 3 newest valid snapshots including the latest.
2. Drafts and revoked snapshots older than 7 days SHALL be deleted.
3. Garbage collection SHALL never delete an asset referenced by a retained snapshot; a deleted
   snapshot that still stores referenced assets SHALL keep only those assets.
4. Pruning SHALL support a dry run that prints the plan without deleting anything.
5. The retention, recovery strategy and lifecycle SHALL be documented in
   `docs/storage-lifecycle.md`, including the rule that raw Wikimedia dump files are never stored.

## Requirement 9 — Run metrics

**User story:** As the maintainer, I want real measurements from every pipeline run, so that
optimization is benchmark-driven and I can cite verified results.

1. Pipeline commands SHALL record a run record: run id, command, git sha, start/end, duration,
   exit status, peak memory, and named counters (requests, bytes downloaded/uploaded, files
   written, snapshot size and file count).
2. Run records SHALL be written to the working lake under `ops/runs/` as Parquet, so they are
   included in snapshots.
3. A dbt model SHALL expose run records for analysis.

## Requirement 10 — CLI

1. `wikitrends` SHALL expose: `config show|validate`, `snapshot publish|list|restore|rollback|prune`,
   `status`, and placeholders `ingest`, `transform`, `validate`, `export`, `run`, `backfill`,
   `rebuild`.
2. Placeholders SHALL exit with a distinct "not implemented" code and name the spec that implements
   them; they SHALL NOT report success.
3. Exit codes: 0 success, 2 configuration error, 3 upstream error, 4 data-quality failure,
   5 storage error, 64 not implemented.

## Completion criteria

- All acceptance criteria covered by tests; all checks pass locally on Windows.
- CI workflow files pass actionlint (CI itself runs once the repository is pushed, which needs owner approval).
- A new contributor can follow `CONTRIBUTING.md` and run all tests.
