# Requirements Document

## Introduction

Spec 12 takes V2 from the offline build to production. It covers the two open cutover gates, the live 54-week backfill, the weekly automation and monitoring, the production deployment, rollback, and the human-gated retirement of V1. It follows the phases in Spec 07 (`design.md`, Migration and rollback), and it does not replace them.

Audit at `cfb5011` (branch `v2`) and `f2f50ce` (`main`):
- Weekly code and tests exist (Spec 08, 09), and the flag, loader and pages exist (Spec 10, 11).
- `v2-weekly.yml` is manual only. Its publish job runs an offline benchmark with synthetic data. It has no live collection or backfill path.
- `ingest-daily.yml` on `main` and `v2` is the V1 daily job. It runs on a cron, `0 7 * * *`, and deploys to Cloudflare Pages with `wrangler pages deploy`.
- `monitor.yml` and `keepalive.yml` from `ARCHITECTURE.md` section 6 are not present on `main` or `v2`.
- `ci.yml` runs no Playwright step. The web job runs check, lint, format, Vitest and build only.
- The restore gate: release `lake-20261225T045839Z-f85fba` has 14 assets and 5,329,509 bytes. The published manifest lists 72 files and 67,613,253 bytes. The owner's figures are 41 files and 6,131,574 bytes. These are not reproduced.

Out of scope: any change to V1 data or history beyond the gated steps in this spec; the Spec 07 phase 6 cleanup until the owner authorizes it by name; changes to product scope.

Phase 12A uses the approved OD-12-1 to OD-12-9 in `design.md`. OD-12-10 remains TBD. Live steps run only when the owner has approved that step.

## Glossary

- **V2_Live_Run**: a run that talks to Wikimedia or publishes to GitHub Releases, as opposed to an offline test.
- **Gate**: an owner-approved condition that must be recorded as met before the next phase.
- **Restore_Reconciliation**: the restore of `lake-20261225T045839Z-f85fba` into an empty folder, with its file count, bytes and checksums compared with the manifest and the owner's figures.
- **Protected_Item**: anything that Requirement 10 says must not change: Git history, tags `v1.0.0` and `v1`, archived specs, and `v2lake-*` releases.

## Requirements

### Requirement 1: Owner gates

**User Story:** As the owner, I want each gate closed by a recorded decision, so that no cutover step runs on an assumption.

#### Acceptance Criteria

1. THE V2_Live_Run SHALL NOT start until the owner has recorded the decision for OD-12-1 (browser-direct lookups, V2-1) in `design.md` and in Spec 07.
2. THE Spec 07 tasks 1.1, 1.2, 1.3, 3.2 and 4.2 SHALL be closed with recorded evidence before Phase 3 starts.
3. WHEN a gate is closed, THE Spec 12 task list SHALL record the commit, the date and the evidence.

### Requirement 2: Restore reconciliation

**User Story:** As the owner, I want the snapshot restore counts to match the manifest, so that rollback relies on data that has been checked.

#### Acceptance Criteria

1. THE Restore_Reconciliation SHALL restore `lake-20261225T045839Z-f85fba` with `wikitrends snapshot restore --id` into an empty lake root, and record the file count, total bytes and the SHA-256 of each file.
2. THE Restore_Reconciliation SHALL compare the result with the published manifest (72 files, 67,613,253 bytes) and list every difference.
3. THE owner's figures (41 files, 6,131,574 bytes) SHALL be explained by a stated counting method, or the gate SHALL stay open (OD-12-2).
4. THE restore SHALL read the release only. It SHALL NOT write to the release or delete any asset.

### Requirement 3: Live backfill

**User Story:** As the maintainer, I want the 54-week history loaded in resumable, checked steps, so that a failure costs one chunk, not the run.

#### Acceptance Criteria

1. THE V2_Live_Run SHALL run only from a manual workflow that uses a protected environment with owner approval (OD-12-3, OD-12-6).
2. THE backfill SHALL keep the Spec 08 budgets: at most 1,134 Top requests and 1,000 resolution requests, paced at 60 requests per minute, with 30-minute checkpoints and a stop before 300 minutes.
3. THE backfill SHALL publish only through the Spec 08 gate and the Spec 09 stored-snapshot checks. A failed check SHALL leave the previous snapshot live.
4. AFTER a run, THE owner SHALL receive a run record with request counts, retries, stored, missing and rejected days, published weeks, bytes and elapsed time, and the snapshot identifier.
5. IF the run stops, THEN a re-run SHALL resume from the last checkpoint and SHALL NOT store a day twice.

### Requirement 4: Weekly automation and monitoring

**User Story:** As the maintainer, I want the weekly run to start itself on schedule and tell me when it stops working.

#### Acceptance Criteria

1. THE weekly schedule SHALL be added only at cutover, at Monday, Tuesday and Thursday 12:00 UTC (Spec 08 decision K4), after the phase 3 gate is closed.
2. THE weekly workflow SHALL hold a concurrency group so that only one run writes to the V2 lake.
3. A monitor workflow SHALL fetch the published week index each day. IF the latest `published_at` is older than 8 days, THEN it SHALL open a GitHub issue and report the snapshot identifier (OD-12-7).
4. THE V2 workflows SHALL use the least privilege that each job needs. The publish job SHALL have `contents: write`, and no other job SHALL have contents write access. Only the stale alert job needs issues write access.

### Requirement 5: Production deployment with the V2 flag

**User Story:** As the owner, I want the production site to show the V2 pages only from a checked snapshot.

#### Acceptance Criteria

1. THE production build SHALL set `WIKITRENDS_V2_UI=1` and `WIKITRENDS_V2_SNAPSHOT` to the snapshot identifier that passed the gate.
2. THE build SHALL fail if the flag is set and the snapshot is missing, invalid or not under the `v2lake-` prefix.
3. THE deployed `_headers` SHALL contain the V2 `connect-src` list, `'self' https://wikimedia.org https://en.wikipedia.org`, and no other host.
4. THE deployment SHALL record its deployment identifier, the git SHA and the snapshot identifier in the Spec 12 closure record (OD-12-4).

### Requirement 6: Production validation

**User Story:** As the owner, I want evidence on the live site before the V1 pages are retired.

#### Acceptance Criteria

1. AFTER deployment, THE checks SHALL confirm HTTP 200 on `/`, `/weekly/`, `/weekly/methodology/`, `/article/`, and each published week page.
2. THE checks SHALL confirm that `/data/v2/meta/weeks.json` lists the expected latest week and that its revision matches the snapshot.
3. THE browser check on the live URL SHALL confirm the CSP header, the absence of any request outside the allowed hosts, one live article lookup (only after OD-12-1 approval), and the error and retry panel.
4. THE accessibility check (axe-core, WCAG 2.2 AA) SHALL pass on each V2 route in production.

### Requirement 7: Rollback

**User Story:** As the owner, I want a tested way back to V1 and to the last good V2 data.

#### Acceptance Criteria

1. THE rollback record SHALL name the V1 Pages deployment `959389f4-39bc-4623-aef3-41d64c38e317` (owner-supplied, to be re-verified before use) as the target for a site rollback.
2. THE V2 data rollback SHALL use `wikitrends snapshot rollback --to <good_id> --yes`, and a rehearsal SHALL show the previous valid snapshot restored with no data change.
3. THE rollback SHALL include disabling the weekly schedule, reverting the merge, and re-enabling the V1 schedule.

### Requirement 8: V1 retirement

**User Story:** As the owner, I want V1 workflows and pages removed only after V2 has run cleanly.

#### Acceptance Criteria

1. THE V1 retirement (phase 5) SHALL start only after four weekly runs are green and the owner has signed off phase 4.
2. THE retirement SHALL remove the V1 daily schedule, the V1 category pages and static topic page sources (V2-2), and SHALL archive the V1 specs.
3. THE retirement SHALL keep `v1.0.0` and the code recoverable from that tag.

### Requirement 9: Human-gated V1 storage cleanup

**User Story:** As the owner, I want any deletion of V1 data to be a named, reviewed action.

#### Acceptance Criteria

1. THE cleanup (phase 6) SHALL start only from an inventory of the `lake-*` releases with sizes and dates, reviewed by the owner.
2. THE cleanup SHALL delete only the items named in a written owner authorization that is recorded before the deletion.
3. THE cleanup SHALL NOT delete any `v2lake-*` release, tag `v1.0.0` or `v1`, Git history, or archived spec.

### Requirement 10: Protected items

**User Story:** As the owner, I want the history and V2 data kept whatever happens to V1.

#### Acceptance Criteria

1. THE Protected_Items SHALL be listed in the Spec 12 closure record and checked after every destructive step.
2. THE checks SHALL confirm that each Protected_Item still exists with the same SHA or digest, before and after a phase.

### Requirement 11: Offline safety of this spec

**User Story:** As the owner, I want every test in this spec to run without the network, and each live step to be explicit.

#### Acceptance Criteria

1. Every automated test added by this spec SHALL run without the network, using fixtures.
2. Each live step SHALL be listed with its approval and its evidence, and SHALL NOT run from an unapproved workflow.
3. No secret SHALL be stored in the repository or in a log.
