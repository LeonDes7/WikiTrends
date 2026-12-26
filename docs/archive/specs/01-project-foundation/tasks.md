# Spec 01 — Project Foundation: Tasks

Owner decisions D1–D10 resolved 2026-12-24 (see requirements.md introduction).
Status: **all tasks complete 2026-12-24**, pending owner review. CI has not run on GitHub yet
because nothing has been pushed (needs owner approval); every CI step was run locally on Windows.

- [x] 1. Initialize repository
  - [x] 1.1 `git init`, `.gitignore`, `.gitattributes`, `.editorconfig`
  - [x] 1.2 `pipeline/` uv project on Python 3.12
  - [x] 1.3 Directory skeleton; LICENSE, NOTICE, DATA_LICENSE.md and the other documents
  - _Requirements: 1.1–1.3, 2.1, 2.3_

- [x] 2. Python quality tooling
  - [x] 2.1 ruff, mypy strict, pytest markers, coverage
  - [x] 2.2 pre-commit (ruff, hygiene hooks, actionlint, gitleaks); Dependabot config
  - _Requirements: 3.1, 3.5_

- [x] 3. Errors, configuration, run context
  - [x] 3.1 Error hierarchy with exit codes
  - [x] 3.2 Pydantic Settings with YAML + `.env` + env; validators; `user_agent_string()`
  - [x] 3.3 Tests
  - _Requirements: 4.1–4.6, 10.3_

- [x] 4. Logging
  - [x] 4.1 JSON formatter, contextvars, redaction; tests
  - _Requirements: 5.1–5.3_

- [x] 5. Working lake
  - [x] 5.1 Key validation and LocalLake with atomic writes; tests (incl. property tests)
  - _Requirements: 6.1–6.4_

- [x] 6. Snapshot store
  - [x] 6.1 Models and backend protocol
  - [x] 6.2 Local backend
  - [x] 6.3 GitHub Releases backend + in-memory fake GitHub API for tests
  - [x] 6.4 SnapshotStore publish/list/restore/rollback with contract tests on both backends
  - [x] 6.5 Retention planner, GC, prune with dry run; tests
  - _Requirements: 7.1–7.9, 8.1–8.4_

- [x] 7. Run metrics
  - [x] 7.1 RunRecorder with peak memory and counters → Parquet; tests
  - _Requirements: 9.1, 9.2_

- [x] 8. CLI
  - [x] 8.1 Typer app: config, snapshot, status, placeholders; exit codes; tests
  - _Requirements: 10.1–10.3_

- [x] 9. dbt and web skeletons
  - [x] 9.1 dbt project with `stg_ops__runs`, `fct_ops__run_counters`; integration tests (pass + seeded failure)
  - [x] 9.2 Astro + React + TS + Tailwind; one page without statistics; format helpers with Vitest; ESLint, Prettier
  - _Requirements: 2.2, 3.1, 9.3_

- [x] 10. CI
  - [x] 10.1 `ci.yml` with SHA-pinned actions, least privilege; actionlint clean
  - _Requirements: 3.1–3.4_

- [x] 11. Documentation
  - [x] 11.1 `docs/storage-lifecycle.md`, `docs/runbooks/snapshots.md`
  - [x] 11.2 CONTRIBUTING (WSL2 + Windows), SECURITY, DEPLOYMENT, DATA_DICTIONARY (ops.runs), CHANGELOG
  - [x] 11.3 Benchmarks page with Spec 01 measurements; update ARCHITECTURE, AGENTS, ROADMAP
  - _Requirements: 1.2, 8.5, Completion criteria_

## Deviations from the original design

- `SnapshotStore.publish` allocates the snapshot id itself (`next_snapshot_id`) so ids are always
  strictly increasing, even when two commands run within the same second. The CLI no longer
  reuses the run id as the snapshot id; the manifest still records the run id.
- `.env` support was added to configuration (precedence: environment > `.env` > YAML > defaults).
- Typer 0.29 vendors click; the CLI catches Typer's public exception classes only.
