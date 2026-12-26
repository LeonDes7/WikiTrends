# Spec 01 — Project Foundation: Design

## Tooling

| Concern       | Tool                                  | Notes                                                             |
| ------------- | ------------------------------------- | ----------------------------------------------------------------- |
| Python env    | uv, Python 3.12                       | `pipeline/pyproject.toml`, `uv.lock` committed, `.python-version` |
| Lint/format   | ruff                                  | Config in `pipeline/pyproject.toml`                               |
| Types         | mypy `--strict` on `src/`             | Pydantic mypy plugin                                              |
| Tests         | pytest, pytest-cov, Hypothesis, respx | Markers: `live` (excluded by default), `dbt`, `slow`              |
| dbt           | dbt-core + dbt-duckdb                 | Project `warehouse/`, profile reads env vars                      |
| Node          | Node 24 LTS, pnpm via Corepack        | `web/package.json#packageManager`                                 |
| Workflow lint | actionlint (via `actionlint-py`)      | Also a pre-commit hook                                            |
| Secret scan   | gitleaks (pre-commit + CI container)  |                                                                   |
| Task running  | `uv run`, `pnpm` scripts              | No Makefile, so native Windows works                              |

## Package layout (`pipeline/src/wikitrends/`)

```
cli.py              # Typer app; exit-code mapping
config.py           # Pydantic Settings: YAML + WIKITRENDS_* env; user_agent()
errors.py           # WikiTrendsError hierarchy with exit codes
logging.py          # JSON formatter, contextvars, redaction
runctx.py           # run_id, git sha, RunContext
ops/metrics.py      # RunRecorder: duration, peak memory, counters → ops/runs/*.parquet
lake/keys.py        # key validation
lake/local.py       # LocalLake (atomic writes)
snapshots/
  models.py         # Pydantic: SnapshotManifest, FileEntry, ReleaseInfo, AssetInfo, SnapshotMeta
  backend.py        # SnapshotBackend protocol (release-like primitives)
  local_backend.py  # directory implementation
  github_backend.py # GitHub Releases REST implementation (httpx)
  store.py          # SnapshotStore: publish, list, restore, rollback, prune
  retention.py      # pure retention planner + GC
```

## Snapshot design

Backends expose release-like primitives only:

```
list_releases() · create_release(tag, body) [draft] · upload_asset(release, name, path)
list_assets(release) · download_asset(release, name, dest) · update_release(release, body, draft, prerelease, make_latest)
get_latest() · delete_asset(release, name) · delete_release(release)
```

`SnapshotStore` holds all logic, so a future R2 backend (objects under
`releases/{tag}/assets/{name}`, `releases/{tag}/release.json`, `latest.json`) implements the same
nine primitives and inherits publish/restore/rollback/prune unchanged.

**Asset naming.** Content assets are named `<sha256>.blob`. GitHub renames assets containing
special characters, so paths like `month=2024-01` cannot be asset names; the manifest maps paths to
hashes. Identical content is stored once per release.

**Release metadata.** The release body holds a fenced JSON block `{"status": "valid"|"revoked"|"pruned", "snapshot_id": …}`.
Tag: `lake-<snapshot_id>`. GitHub's native "latest release" flag is the latest-valid pointer;
revoked snapshots are also marked `prerelease` so GitHub never selects them as latest.

**Publish sequence.**

```
1 build manifest (walk lake, sha256) ──► 2 resolve parent = latest valid
3 dedup: reuse location of files whose (path, sha256) match the parent
4 check limits (asset size, asset count) ── fail → nothing created
5 create draft release ──► 6 upload new blobs + manifest.json
7 verify: asset names and sizes match the manifest ── fail → draft stays, error
8 single update: draft=false, status=valid, make_latest=true   ← commit point
```

GitHub limits [Verified 2026-12-24, docs]: up to 1,000 assets per release, each under 2 GiB, no
limit on total release size or bandwidth.

**Restore.** Read manifest (latest or id) → validate paths → for each file: skip if local SHA-256
matches → download blob from `stored_in` release to a temp file → verify SHA-256 → rename.

**Retention and GC.** `plan_retention()` is a pure function of (snapshots, manifests of kept
snapshots, now, policy). Output: snapshots to keep, releases to delete, and per-release assets to
delete. A deleted snapshot whose blobs are still referenced becomes `pruned`: its manifest and
unreferenced blobs are removed, referenced blobs stay.

**Authentication.** GitHub backend reads `GITHUB_TOKEN` (Actions provides it; the workflow grants
`contents: write` only to jobs that publish). Downloads request the asset API with
`Accept: application/octet-stream` and follow the 302 manually without the Authorization header.

## Run metrics

`RunRecorder` wraps pipeline commands. Peak memory: `resource.getrusage(RUSAGE_SELF).ru_maxrss`
on POSIX (KiB on Linux), `psutil.Process().memory_info().peak_wset` on Windows. Counters are a
`dict[str, int]` incremented by components. The record is one row written with DuckDB `COPY … TO
'ops/runs/run=<run_id>.parquet'`. dbt model `stg_ops__runs` reads `ops/runs/*.parquet`.

## Configuration (excerpt)

```yaml
user_agent: { client: WikiTrends, contact: null } # WIKITRENDS_USER_AGENT__CONTACT
http: { requests_per_minute: 60, concurrency: 1, timeout_s: 30, max_retries: 6 }
lake: { root: .lake }
snapshots:
  backend: local # local | github_release
  local_root: .snapshots
  github_repo: null # owner/wikitrends
retention:
  {
    keep_daily_days: 14,
    keep_monthly: 12,
    keep_yearly: true,
    min_valid: 3,
    stale_draft_days: 7,
  }
```

## CI (`.github/workflows/ci.yml`)

Jobs: `python` (matrix ubuntu/windows: ruff, mypy, pytest), `dbt` (ubuntu: pytest -m dbt),
`web` (pnpm: astro check, eslint, prettier, vitest, build), `workflows` (actionlint), `secrets`
(gitleaks container). Top-level `permissions: contents: read`. Actions pinned to SHAs.

## Testing

- Config: load, env override, invalid keys, contact validation, rate ceiling, secret hiding.
- Logging: JSON shape, run_id, redaction of keys and values.
- Lake: key validation (property-based), atomic write leaves no temp files on failure.
- Snapshots: one contract suite run against the local backend and the GitHub backend (the GitHub
  backend against an in-memory fake GitHub API via `httpx.MockTransport`). Covers publish, dedup,
  failure before commit, verification failure, restore with hash check, tampered blob, path
  traversal in manifest, rollback, limits.
- Retention: pure-function tests for each rule and GC safety (Hypothesis: no referenced blob is
  ever deleted).
- Metrics: record written and readable; dbt integration test builds `stg_ops__runs` from it.
- CLI: help, exit codes, placeholders return 64.
