# Design Document

## Overview

Spec 12 runs the migration that Spec 07 (`design.md`, Migration and rollback) lays out in phases 0 to 6. It closes the two gates that block cutover, runs the live 54-week backfill, adds the V2 automation, monitoring and deployment, and gives the rollback and retirement steps their own gates. It adds workflows only where the current ones cannot do the job, and it leaves V1 files unchanged until the phase 3 cutover is approved.

Labels: **[Done]** present and verified; **[Open]** not done; **[Owner]** needs an owner decision or action.

## Current state audit (commit cfb5011 on v2, f2f50ce on main)

| Item | Where | Status |
|---|---|---|
| V2 weekly code and tests | `pipeline/src/wikitrends/weekly/`, Specs 08 and 09 | [Done] offline |
| V2 flag and pages | `WIKITRENDS_V2_UI`, `web/src/v2/`, Specs 10 and 11 | [Done] offline. Flag-off build equals `main` (44 of 44 files) |
| Live weekly workflow | `.github/workflows/v2-weekly.yml` | [Open]. Manual only. Its `publish` job runs an offline benchmark with synthetic data. No live collection or backfill |
| V1 daily workflow | `ingest-daily.yml` on `main` and `v2` | [Owner]. Cron `0 7 * * *`. Deploys to Pages with `wrangler pages deploy`. Keep until phase 3 |
| V1 backfill workflow | `backfill.yml` | [Done] for V1. Not used by V2 |
| Monitor and keepalive | `ARCHITECTURE.md` section 6 lists `monitor.yml` and `keepalive.yml` | [Open]. Neither file exists on `main` or `v2` |
| Playwright in CI | `ci.yml` web job: check, lint, format, Vitest, build | [Open]. No e2e step. The flagged suite skips without a flagged build |
| Snapshot commands | `wikitrends snapshot publish, list, restore, rollback, prune` | [Done]. Reused |
| Restore runbook | `docs/runbooks/snapshots.md` | [Done]. Reused |
| Launch checklist | [V1 launch history](../../../docs/archive/v1-launch.md) (Phase 6B) | [Done] for V1. Referenced by this spec |
| Snapshot restore gate | release `lake-20261225T045839Z-f85fba`: 14 assets, 5,329,509 bytes (read on 2026-12-25). Manifest: 72 files, 67,613,253 bytes. Owner: 41 files, 6,131,574 bytes | [Open]. Not reproduced |
| Browser-direct lookups | Spec 07 V2-1 | [Owner]. Open |
| Environment names | code: `WIKITRENDS_V2__ENABLED` (pipeline), `WIKITRENDS_V2_UI`, `WIKITRENDS_V2_SNAPSHOT` (web). Spec 07 phase 1 says `WIKITRENDS_V2_LIVE` | [Owner]. Naming mismatch (OD-12-5) |
| Pages project for V2 | Spec 07 phase 2 says a separate project. The V2 preview runs on Workers (`wikitrends-v2-preview.hingzhang47.workers.dev`) | [Owner]. Choose the target (OD-12-4) |
| Rollback target | V1 deployment `959389f4-39bc-4623-aef3-41d64c38e317`, build `0996cea` | [Owner-supplied]. Re-verify before use |

## Gates

| Gate | Source | Status | Closed when |
|---|---|---|---|
| V2-1 browser-direct lookups | Spec 07 V2-1 | Conditionally approved | Repeat live probe on production |
| Restore reconciliation | Spec 07 design, phase 0 and phase 3; Spec 07 task 1.3 | Reconciled | See restore-reconciliation.md |
| Audit ledger | Spec 07 task 1.1 (failed run log, Actions variables, billing, notifications) | [Open] | Evidence recorded |
| Pages build accounting | Spec 07 task 1.2 | [Open] | Evidence recorded |
| Top endpoint review | Spec 07 task 3.2 (automated traffic and redirects in official docs) | [Open] | Review recorded |
| Requirements agreement | Spec 07 task 4.2 | [Open] | Audit recorded |
| Checkpoint | Spec 07 task 5 | [Open] | All of the above |

## Binding owner decisions for Phase 12A

Recorded 2026-12-26 UTC against `cfb5011`. These decisions supersede the initial alternatives below.

| ID | Status | Decision |
|---|---|---|
| OD-12-1 | Approved conditionally | V2-1 allows plain browser GETs to wikimedia.org and en.wikipedia.org only, with disclosure, shared 60/min pacing, Retry-After handling and a repeat probe on production. |
| OD-12-2 | Approved and reconciled | [Read-only CLI restores and file-by-file evidence](restore-reconciliation.md). |
| OD-12-3 | Approved for 12B; written go 2026-12-26 | Manual protected 54-week backfill, budgets 1,134 Top, 1,000 resolution, 60 per minute, 330 minutes. Budgets are per dispatch in the code (blocker B-1 for chunking). No live execution in 12A. |
| OD-12-4 | Approved target | Existing Cloudflare Pages project `wikitrends`. Deployment needs a later gate. |
| OD-12-5 | Approved | Keep `WIKITRENDS_V2__ENABLED`, `WIKITRENDS_V2_UI` and `WIKITRENDS_V2_SNAPSHOT`. |
| OD-12-6 | Approved as amended | Dispatch only for v2-weekly.yml (including backfill), monitor.yml and keepalive.yml. Add one synthetic flagged CI job. OD-12-11 subsequently allows the preview workflow only. No schedules. |
| OD-12-7 | Approved | Alert strictly after 8 days since latest publication. |
| OD-12-8 | Approved | Require four green weekly runs and owner sign-off before retiring V1. |
| OD-12-9 | Approved | Keep every lake-* release until specific written authorization. |
| OD-12-10 | TBD | No cutover date or authorization until all gates close. |
| OD-12-11 | Approved 2026-12-26, task 5.1 | Manual preview only on the existing `wikitrends` Pages project. The protected `v2-publish` job targets `v2-preview`. Production remains disabled. Amends OD-12-6 only for this path. |
| OD-12-12 | Approved 2026-12-26 for cutover only | `monitor.yml` gets a daily schedule at cutover. `keepalive.yml` stays manual-only. No schedule before the phase 3 gate. |

## Original alternatives

| ID | Decision | Options | Recommendation and reason |
|---|---|---|---|
| OD-12-1 | Browser-direct lookups (V2-1) | A: approve, with conditions: the CSP allows only the two hosts, the shared 60 requests per minute pacing applies, Retry-After is honoured, the disclosure stays, and the live probe is repeated on the production URL. B: reject, and build a cached proxy under a separate approval (Spec 07 Req 7.6). C: defer, which delays cutover | **A.** The live probe passed (Spec 07 task 3.1). Visitors' browsers make the requests, so the data policy's rule about our infrastructure is not affected. Option B needs more infrastructure and an approval of its own |
| OD-12-2 | Restore reconciliation method | A: owner supplies the 41-file list and its counting method. B: Kiro restores the release with the CLI, records the counts and checksums, and lists every difference from the manifest. Owner figures are then explained or left open | **B**, with A added if the owner can name the files. The reproduced result is the basis for rollback |
| OD-12-3 | Live backfill | A: approve one manual run in resumable chunks, within the Spec 08 budgets (1,134 Top, 1,000 resolution, 60 per minute, 30-minute checkpoints, under 300 minutes). B: defer | **A.** The provisional estimate is about 1,260 requests, about 21 minutes before retries (Spec 08, provisional). The run is recorded |
| OD-12-4 | Pages target for V2 production | A: the same production Pages project, so the domain and deployment history stay and the rollback target is one step away. B: a new project | **A.** Keeps `959389f4` as a rollback target. Changes Spec 07 phase 2 wording |
| OD-12-5 | Environment variable names | A: keep the code names: `WIKITRENDS_V2__ENABLED`, `WIKITRENDS_V2_UI`, `WIKITRENDS_V2_SNAPSHOT`, and update Spec 07 phase 1. B: rename the code to `WIKITRENDS_V2_LIVE` | **A.** The code and its tests already use these names |
| OD-12-6 | Workflow changes | See binding amendment above | Only V2 paths and the new CI job are approved. |
| OD-12-7 | Monitoring threshold | A: alert and open an issue when the latest `published_at` is older than 8 days. B: other threshold | **A.** Weekly cadence with one day of slack |
| OD-12-8 | V1 retirement timing | A: after four green weekly runs and the owner's sign-off (Spec 07 phase 4). B: earlier | **A** |
| OD-12-9 | V1 `lake-*` retention | A: keep all until a named, written authorization (V2-2). B: automatic deletion after a fixed period | **A.** Deletion is human-gated by design |
| OD-12-10 | Cutover date and sign-off | Owner picks the date after every gate is closed | Owner decision |

## Phase 12A operating notes

- Dispatch defaults to offline verification. The live job requires the v2 ref, explicit weekly or backfill selection, repository variable WIKITRENDS_V2__ENABLED=1 and the v2-publish environment. Before 12B configure its required owner reviewer and confirm dispatch availability from the default branch. No repository settings were enabled in 12A.
- The job runs python -m wikitrends.weekly.operations. Weekly mode collects and publishes the last closed UTC week. Backfill mode resumes the rolling 54-week window from verified checkpoints. A shared concurrency group serializes both operations. The tag target is the dispatch SHA. Remote pruning and deletion are disabled. Only the publishing job has contents write permission.
- Review the job summary for counts, reason and snapshot ID. A time or budget stop requires review before another dispatch. A failed staging check leaves the previous valid release available.
- The monitor reads the latest valid V2 export index and matching board, where the publication timestamp lives. Age over eight days or an empty publication triggers an issue and a failed job. Missing or corrupt snapshots fail the read job. Only the separate alert job can write issues. Manual keepalive reports workflow states and warns after 50 days without a push. It never manufactures commits or changes schedules.
- The browser job installs locked dependencies during setup and uses Chrome on the runner. The build and tests run with offline package settings and synthetic data. Playwright intercepts external article requests.

## OD-12-11 preview safeguards

The workflow accepts a full V2 release tag and checks it before checkout. Use the read-only entry point from `pipeline/` with `GITHUB_REPOSITORY` and a contents-read `GITHUB_TOKEN` in the environment.

```text
python -m wikitrends.weekly.restore --id <v2lake-tag> --output <existing-temporary-parent>
```

The command restores the selected valid manifest into a fresh staging directory, checks each file size and SHA-256 through SnapshotStore and runs the Spec 09 integrity checks. It promotes the directory to `<existing-temporary-parent>/<v2lake-tag>` after verification. An existing destination, revoked or unknown ID, or failed check stops the restore. There is no fallback to the latest release.

The protected job builds with the flag on and the verified directory. It checks CSP, the home page, article lookup, methodology, weekly index and every indexed week. Only the final step receives Pages credentials. It requires the project name `wikitrends` and checks the [Pages project production branch](https://developers.cloudflare.com/api/pages/methods/get/) before targeting `v2-preview`. The deployment URL and ID come from [Wrangler structured output](https://developers.cloudflare.com/changelog/post/2025-11-03-wrangler-output-file/). The summary also records the dispatch SHA and input tag.

[GitHub manual dispatch](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/manually-run-a-workflow) requires the workflow on the default branch. Adding it there requires separate authorization. The implementation stays on `v2` and no deployment was dispatched.

## Architecture

```mermaid
flowchart LR
  G[Gates] --> R[Restore check] --> B[Live backfill]
  B --> P[Preview rehearsal]
  P --> C{Phase 3 approved}
  C -->|yes| D[Production deploy, schedule on]
  D --> O[Observe: 4 green weekly runs]
  O --> T[Phase 5 retire V1 workflows and pages]
  T --> X[Phase 6 cleanup, only by written authorization]
  D -.rollback.-> V1[Pages: recorded V1 deployment]
  D -.rollback.-> S[Snapshot: previous valid v2lake- id]
```

### Phase table

| Phase | Work in this spec | Exit | Rollback |
|---|---|---|---|
| 0 Stabilize V1 | Gates in the table above; restore check | Restore reconciled; Spec 07 checkpoint closed | None needed |
| 2 Preview | Live backfill to a `v2lake-` snapshot; preview rehearsal; weekly manual runs | Run records and acceptance checklist signed | Stop; V1 unchanged |
| 3 Cutover | Protected deploy with `WIKITRENDS_V2_UI=1`; schedule added; V1 schedule disabled | Production checks (Requirement 6) pass | Re-promote the V1 deployment, revert the merge, re-enable the V1 schedule |
| 4 Observe | Four weekly runs | All green and owner sign-off | As phase 3 |
| 5 Retire | Remove the V1 daily schedule, V1 category and static topic sources, archive V1 specs | Owner approval | Restore code from tag `v1.0.0` |
| 6 Cleanup | Delete only authorized `lake-*` releases | Inventory reviewed and authorization recorded | None for deleted data |

## Components and Interfaces

| Component | Purpose | Change |
|---|---|---|
| `.github/workflows/v2-weekly.yml` (backfill mode) | Manual live backfill in chunks, with a protected environment and a run record | New (OD-12-6) |
| `.github/workflows/keepalive.yml` | Manual activity and workflow health check | New |
| `.github/workflows/monitor.yml` (new) | Manual freshness check until cutover and issue on failure | New (OD-12-7) |
| `.github/workflows/v2-weekly.yml` | Add a live publish job with a concurrency group; schedule absent until phase 3 | Extended |
| `.github/workflows/ci.yml` | Add one job that runs the flagged Playwright and axe suites | Extended (OD-12-6) |
| `pipeline/src/wikitrends/weekly/reconcile.py` (new) | Restore check: counts, bytes, SHA-256 and difference list for a release, read-only | New |
| `pipeline/tests/test_reconcile.py` (new) | Offline tests with a fixture manifest | New |
| `web/src/lib/weeklySnapshot.ts` | Already rejects unsafe names and symlinks | Reused |

Live commands (manual, after approval only): `uv run wikitrends snapshot restore --id <id>` into an empty root; `uv run python -m wikitrends.weekly.operations backfill` with `WIKITRENDS_V2__ENABLED=1` in the protected job; `uv run wikitrends snapshot rollback --to <id> --yes` only in a rehearsal copy until the owner authorizes a rollback.

## Data Models

Run record (`ops/runs/<run_id>.json`, written by Spec 08): `top_requests`, `top_retries`, `resolution_requests`, `days_stored`, `days_missing`, `days_rejected`, `weeks_published`, `records_published`, `bytes_published`, `reason`, `peak_memory_bytes`, `duration_s`.

Restore report (`reconcile.py` output, JSON): `release`, `files`, `bytes`, `sha256_by_path`, `manifest_files`, `manifest_bytes`, `differences[]` (path, kind: missing, extra, size, digest), `owner_figures` (optional, as supplied), `checked_at`.

Closure record (per gate): `gate`, `decision_or_evidence`, `commit`, `date`, `run_id` or `release`, `status` (open, closed).

## Error Handling

| Condition | Behaviour |
|---|---|
| Restore fails verification | Keep the previous valid state; write the report; stop |
| Backfill stops at a chunk boundary | Re-run resumes from the checkpoint; no day stored twice |
| Gate check fails at publish | Exit 4; the previous snapshot stays live |
| Deploy build has a missing or invalid snapshot | Build fails before upload |
| Monitor finds a stale week | Open an issue; send the owner notice; no automatic rollback |
| Live probe fails after deploy | Stop; re-promote the V1 deployment if the owner decides |

## Correctness Properties

### Property 26: Restore reconciliation
For any release fixture and manifest, the restore report lists exactly the differences between the restored files and the manifest. When they match, the report has no differences and its totals equal the manifest's totals.
**Validates: Requirements 2.1, 2.2**

### Property 27: Resume equivalence
For any day list, any stop point and any number of restarts, the stored day set equals an uninterrupted run's set, and no day is stored twice.
**Validates: Requirements 3.5**

### Property 28: Rollback fidelity
For any sequence of snapshots, rolling back to a valid identifier and restoring gives the same files and digests as that snapshot.
**Validates: Requirements 7.2**

### Property 29: Protected items survive cleanup
For any authorized deletion set, the cleanup removes only named `lake-*` items and never a `v2lake-*` release, tag `v1.0.0` or `v1`, a Git object or an archived spec.
**Validates: Requirements 9.2, 9.3, 10.2**

## Testing Strategy

- Offline tests, with fixtures and no network: Properties 26 to 29 in `pipeline/tests/test_reconcile.py` and the existing weekly tests.
- Build tests: the deploy build fails for a missing, invalid or non-`v2lake-` snapshot (Requirement 5.2), and the `_headers` check runs on the built output (Requirement 5.3).
- The flagged Playwright and axe suites run in the new CI job (OD-12-6).
- Live steps (restore, backfill, deploy, live probe, rollback) are manual, logged and approved one at a time. They are not in the default CI.

## Risks

| Risk | Mitigation |
|---|---|
| The owner's restore figures cannot be explained | The gate stays open. Rollback relies only on the reproduced restore |
| The Wikimedia access policy (User-Agent, rate limits) changes during the backfill | Recheck the policy before the run. Stop and record if the limit changes |
| The browser-direct probe fails on production | Stop before the schedule is added. Owner decides between proxy and deferral |
| GitHub release limits (1,000 assets) | Spec 07 publish guard refuses the snapshot. Compact old partitions first |
| The preview on Workers and the production Pages project diverge | Rehearse with the same build artifact and compare the `_headers` output |

## Open Decisions

OD-12-10 remains TBD. Production, schedules and retirement are separate gated actions.
