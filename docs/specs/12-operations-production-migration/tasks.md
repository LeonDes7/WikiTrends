# Implementation Plan

## Overview

Spec 12 is the migration. Its tasks follow the phases in Spec 07. Coding tasks (new workflows, the restore check, tests) come first. Live steps are separate, manual and approved one at a time. OD-12-1 through OD-12-9 are approved. OD-12-10 remains TBD.

## Tasks

- [ ] 1. Owner gates
  - [x] 1.1 Record the OD-12-1 decision (browser-direct lookups, V2-1) in Spec 07 and in this spec
    - _Requirements: 1.1_
  - [x] 1.2 Close Spec 07 tasks 1.1, 1.2, 1.3, 3.2 and 4.2, recording the commit, date and evidence for each
    - Closed 2026-12-26. Spec 07 tasks 1.1, 1.2 and checkpoint 5 are closed on owner confirmation. Tasks 1.3, 3.2 and 4.2 were closed earlier.
    - _Requirements: 1.2, 1.3_

- [x] 2. Restore reconciliation
  - [x] 2.1 Write `reconcile.py`, which restores a release into an empty root with the snapshot CLI and writes the counts, bytes and SHA-256 of each file, read-only
    - _Requirements: 2.1, 2.4_
  - [x] 2.2 Compare the result with the published manifest, list every difference, and record the owner figures and their counting method (OD-12-2)
    - _Requirements: 2.2, 2.3_
  - [x] 2.3 Write the restore reconciliation property test with a fixture manifest
    - **Property 26: Restore reconciliation**
    - **Validates: Requirements 2.1, 2.2**

- [ ] 3. Live backfill
  - [x] 3.1 Add backfill mode to `v2-weekly.yml`: manual dispatch, a protected environment, a concurrency group, a 330-minute timeout, and a scoped token (OD-12-3, OD-12-6)
    - _Requirements: 3.1, 3.2, 4.4_
  - [x] 3.2 Run the backfill in resumable chunks, each writing a run record to `ops/runs`
    - Done as one dispatch, `V2 weekly and backfill #1` (run `51889127317`), branch `v2`, commit `74c4d77`, operation `backfill`. Verify jobs succeeded: 1 minute 32 seconds (ubuntu) and 4 minutes 28 seconds (Windows). The publish job waited for approval, then ran 20 minutes 43 seconds. Run total 26 minutes 22 seconds, inside the 330-minute limit.
    - _Requirements: 3.2, 3.4_
  - [x] 3.3 Validate the result: the Spec 09 stored-snapshot checks over all 54 weeks, the publish gate, and a comparison of the counts with the provisional estimate
    - Verified 2026-12-26 with an independent read-only restore (see Verified results below): all 54 published weeks pass S1 to S3 and G1 to G4 and the silver and gold JSON equivalence checks. The publish gate passed in the run.
    - Counts against the provisional estimate: Top requests 386 (estimate 378, plus 8 retries); resolution requests 358 (estimate 882). The estimate was derived from the Spec 07 distinct-title count and did not account for title reuse across weeks, so the lower actual figure is expected but not itemized. Every count is within the approved budgets.
    - _Requirements: 3.3_
  - [ ] 3.4 Write the resume property test, then run a stop-and-resume drill on a chunk
    - Not performed. The backfill completed in one dispatch, so no resume occurred. This drill is required before any resumed or second dispatch. The offline resume test (Property 27) remains the only evidence for resume behaviour.
    - **Property 27: Resume equivalence**
    - **Validates: Requirements 3.5**

- [x] 4. Automation and monitoring
  - [x] 4.1 Add manual `keepalive.yml` and `monitor.yml` for a check of the latest `published_at`, with an issue when it is older than 8 days (OD-12-7)
    - _Requirements: 4.3_
  - [x] 4.2 Add the flagged e2e job to `ci.yml` for the weekly and article suites (OD-12-6)
    - _Requirements: 11.1_
  - [x] 4.3 Add the live publish job to `v2-weekly.yml` with a concurrency group. Do not add a schedule
    - _Requirements: 4.1, 4.2_
  - [x] 4.4 At phase 3, after the gate closes, add the cron schedule Monday, Tuesday and Thursday at 12:00 UTC for `v2-weekly.yml`, and a daily schedule for `monitor.yml` (OD-12-12). `keepalive.yml` stays manual-only
    - _Requirements: 4.1_

- [x] 5. Deployment with the V2 flag
  - [x] 5.1 Write the gated V2 deploy path approved under OD-12-11: manual, preview-only with production disabled, building with `WIKITRENDS_V2_UI=1` and a pinned `WIKITRENDS_V2_SNAPSHOT`, deploying to the existing `wikitrends` Pages project
    - _Requirements: 5.1_
  - [x] 5.2 Test that the build fails for a missing, invalid or non-`v2lake-` snapshot
    - Done: `wikitrends.weekly.restore` rejects non-`v2lake-` IDs before any network call, requires the V2 store, restores into a fresh lake with a size and SHA-256 check per blob, and runs `verify` before promotion. CI run `51895932350` on `cc63ce0`: success.
    - _Requirements: 5.2_
  - [x] 5.3 Test the built `_headers` for the V2 `connect-src` list and no other host
    - Done: the live preview `connect-src` is exactly `'self' https://wikimedia.org https://en.wikipedia.org` (checked 2026-12-26), and the deploy step asserts it before publishing.
    - _Requirements: 5.3_
  - [x] 5.4 Rehearse the same build as a preview, then record the deployment identifier, git SHA and snapshot identifier
    - Done 2026-12-26: deployment `14ce7fe3` (URL hash, the first 8 characters of the deployment ID), git SHA `cc63ce0`, snapshot `v2lake-20261226T033419Z-30be1b`, run `51904015667`, conclusion success. The full deployment UUID is in the job summary and is still to be recorded from it.
    - _Requirements: 5.4_

- [x] 6. Production validation
  - [x] 6.1 Run the HTTP and freshness checks on the live routes and record the results
    - Done 2026-12-26 against `https://wikitrends.pages.dev`. HTTP 302 to `/weekly/` on `/`, `/rankings/`, `/categories/`, `/topics/` and `/compare/`, and on the slug paths `/topics/earth/`, `/categories/science/` and `/rankings/science/`. HTTP 200 on `/weekly/`, `/weekly/methodology/`, `/article/`, `/data/v2/meta/weeks.json` (54 weeks, latest `2026-12-14`, none withheld) and all 54 `/weekly/<monday>/` pages. V1 data files `/data/v1/*` still return 200 for rollback. Production `959389f4` listed as previous production: confirmed by the owner in the Pages dashboard.
    - Preview portion done 2026-12-26 (see Verified preview deployment).
    - _Requirements: 6.1, 6.2_
  - [x] 6.2 Run the browser and axe-core checks on the live URL; run the lookup step only after OD-12-1 is approved
    - Done 2026-12-26. Axe-core (WCAG 2.0, 2.1 and 2.2 A and AA tags) found no violations on `/weekly/`, `/weekly/methodology/`, `/article/` and `/weekly/2026-12-14/` at 390 and 1280 pixels. The V2-1 browser probe ran on production: search for `Earth`, opened the first result, which rendered the heading `Earth`, one chart canvas, and a 30-row data table, with no alerts, no failed requests and no console errors. Only `wikitrends.pages.dev`, `en.wikipedia.org` and `wikimedia.org` were contacted. That was the approved one-time probe under OD-12-1.
    - _Requirements: 6.3, 6.4_

- [x] 7. Rollback
  - [x] 7.1 Rehearse the SnapshotStore rollback operation on an isolated V2 fixture copy, then restore and compare the digests
    - **Property 28: Rollback fidelity**
    - **Validates: Requirements 7.2**
  - [x] 7.2 Write the Pages rollback procedure with the V1 deployment identifier, re-verified before any use
    - R1 documents the Pages rollback procedure. The owner confirmed in the Cloudflare Pages dashboard that `959389f4` remains listed as the previous production deployment. Check availability again before rollback.
    - _Requirements: 7.1, 7.3_

- [ ] 8. V1 retirement
  - [ ] 8.1 After four green weekly runs and sign-off, remove the V1 daily schedule from `ingest-daily.yml`
    - _Requirements: 8.1_
  - [ ] 8.2 Remove the V1 category and static topic page sources (V2-2), archive the V1 specs, and keep tag `v1.0.0`
    - _Requirements: 8.2, 8.3_

- [ ] 9. Human-gated cleanup
  - [ ] 9.1 Produce the `lake-*` inventory with sizes and dates, and record the owner's review
    - _Requirements: 9.1_
  - [ ] 9.2 Delete only the items named in a recorded authorization, and check the protected items before and after
    - **Property 29: Protected items survive cleanup**
    - **Validates: Requirements 9.2, 9.3, 10.2**

- [ ] 10. Protected items
  - [ ] 10.1 Record the SHA or digest of each protected item in the closure record, and check them at the end of each phase
    - _Requirements: 10.1, 10.2_

## Phase 12A evidence

| Gate | Date (UTC) | Code under audit | Evidence | Status |
|---|---|---|---|---|
| OD-12-1 | 2026-12-26 | cfb5011 | Owner decision and Spec 07 update, two-host policy and mocked retry tests | Conditionally approved, production probe pending |
| OD-12-2 | 2026-12-26 | cfb5011 | [Audit](restore-reconciliation.md), full run 20261226T022651Z-cc9031, subset run 20261226T022757Z-041192 | Reconciled |
| OD-12-3 | 2026-12-26 | cfb5011 | Offline stop/resume tests and fake release transport only | Live run reserved for 12B |
| OD-12-10 | 2026-12-26 | cfb5011 | Other Spec 07 evidence and owner sign-off outstanding | TBD |

Preserve Git history, archived specs, V1 tags and all V1 and V2 releases. No deployment, rollback, schedule or release cleanup authorization follows from this evidence.

### Phase 12A closure (commit 74c4d77, branch v2)

- CI run `51885550497` on `74c4d77` completed with conclusion success. All eight jobs passed, including `v2-browser` (synthetic flagged build, Playwright and axe on runner Chrome). Verified through the GitHub API.
- Restore reconciliation (OD-12-2), read-only CLI restores on 2026-12-26 UTC. Full restore: 72 payload files, 67,613,253 bytes, every payload matches its manifest size and SHA-256. Subset restore with five prefixes: 41 files, 6,131,574 bytes, matching the owner's figures. The owner's original command was not supplied. The release holds 14 assets (5,329,509 bytes): 13 new blobs and the manifest, deduplicated to 72 logical paths. Each restore directory also contains one CLI-written run record that is not in the release. Evidence: `restore-reconciliation.md` and `restore-audit.json`.
- Gate closed: the restore gate is recorded as reconciled in Spec 07 (design gate table and Phase 3 paragraph) and in Spec 12. The Spec 08 handoff is updated to match.
- Workflows: `v2-weekly.yml` verifies offline on `v2` only. Its publish job is gated by the `v2-publish` environment and `vars.WIKITRENDS_V2__ENABLED`. `monitor.yml` and `keepalive.yml` are manual only. `ci.yml` gains one job, `v2-browser`. V1 workflows (`ingest-daily.yml`, `backfill.yml`, `study.yml`) are unchanged against `main`. No V2 workflow has a schedule.
- Owner decisions: OD-12-1 approved conditionally; OD-12-2 approved and reconciled; OD-12-3 approved for 12B only; OD-12-4 approved (existing `wikitrends` Pages project); OD-12-5 approved; OD-12-6 approved as amended (binding table in the design); OD-12-7 to OD-12-9 approved; OD-12-10 open.
- Spec 07 task 1.3 (web checks at HEAD and a restore of the latest V1 snapshot) is closed by the CI web job on `74c4d77` and the restore above.
- Limits of this evidence: `keepalive.yml` only reports repository activity. The `v2-publish` environment cannot be read without owner access, so its protection rules are unverified.

### Gates before Phase 12B (live backfill, then production cutover)

Ordered. Each step needs a recorded result before the next one starts.

Owner confirmation 2026-12-26: items 1, 2, 3, 4, 7 and 9 are closed (items 1 to 4 and 7 with the Spec 07 evidence; item 9 by the written go below). Item 11 is the run itself. Item 19 is the cutover date and is not needed for the backfill.


Status 2026-12-26:
- Closed: 5 (task 3.2) and 6 (task 4.2), both in Spec 07 with evidence. 10 (verified on `74c4d77`: CI run `51885550497`, no schedule in V2 workflows). 12 (OD-12-11). 15 (OD-12-12). 8 (recheck below).
- Open: 1, 2 (Spec 07 dashboard fields), 3 (create or confirm `v2-publish`), 4 (confirm `WIKITRENDS_V2__ENABLED` is unset or `0`), 7 (Spec 07 checkpoint 5), 9 (written go). 11 is the run itself. 19 is the cutover date.
- Cutover-only, not needed for the backfill: 13, 14, 16, 17, 18.
- Recheck, 2026-12-26: the 2026 rate limits allow 200 requests per minute to unauthenticated requests with a compliant User-Agent and to browser requests. Unidentified clients get 10 per minute. Concurrency should stay at 3 or fewer. A 429 or 503 carries `Retry-After`. Without it, wait at least 5 seconds or back off exponentially. Our plan is 60 per minute, concurrency 1, and a User-Agent that names the repository. This remains within the policy. Recheck on the run day.
- Cloudflare limits recheck, 2026-12-26: Pages Free allows 500 builds per month and one build at a time. Deployments are kept for 30 days, except the 100 most recent and the current production deployment. Rollback to `959389f4` is therefore time-limited unless it is still among those.


1. Spec 07 task 1.1: record the failed-run log, Actions variables (`WIKITRENDS_V2__ENABLED` unset or `0`), billing and notification settings. Owner.
2. Spec 07 task 1.2: record Pages build accounting and deployment retention from the dashboard. Owner.
3. Create GitHub environment `v2-publish` with required reviewers (owner) and deployment branches limited to `v2`. Confirm the protection rules on the settings page. A run that creates the environment before its rules exist bypasses the approval gate. Owner.
4. Keep `vars.WIKITRENDS_V2__ENABLED` unset or `0` until the 12B run is approved. Owner.
5. Spec 07 task 3.2: review the Top endpoint's treatment of automated traffic and redirects in the official docs, and record the result. Kiro.
6. Spec 07 task 4.2: audit Spec 07 requirements and design for agreement after tasks 1 to 3. Kiro.
7. Spec 07 checkpoint 5, then Spec 12 task 1.2 closed with the evidence from steps 1 to 6. Kiro.
8. Recheck the Wikimedia access policy and the current rate limits on the run day, and record them. Kiro.
9. Owner's written go for the 12B backfill, with the date, budgets (1,134 Top, 1,000 resolution, 60 per minute, 330 minutes) and the named approver. Owner.
10. Run the offline checks on `v2` HEAD and confirm that no V2 workflow has a schedule. Kiro.
11. Run the chunked backfill (task 3.2), then the stored-snapshot checks over 54 weeks and the publish gate (task 3.3), then the stop-and-resume drill (task 3.4). Kiro, with owner approval of each run.
12. Owner decides the deploy path. OD-12-6 does not approve a deployment workflow, so task 5.1 is blocked until this decision. Owner.
13. Preview rehearsal of the same build: snapshot guard (task 5.2), `_headers` check (task 5.3), deployment record (task 5.4). Kiro.
14. Rollback rehearsal on a copy (task 7.1), and re-verify V1 deployment `959389f4-39bc-4623-aef3-41d64c38e317` (task 7.2). Kiro, then owner.
15. Decide whether `monitor.yml` gets a daily schedule at cutover, as OD-12-7 implies, and whether `keepalive.yml` needs one. Owner.
16. Replace the four `github.ref == 'refs/heads/v2'` guards in `v2-weekly.yml`, `monitor.yml` and `keepalive.yml` with the post-merge rule before merging `v2` to `main`. Otherwise these workflows do nothing on `main`. Kiro, with owner approval of the merge.
17. Phase 3 steps from Spec 07, one at a time with owner approval: disable the V1 schedule, merge `v2`, deploy to the production Pages project, enable the V2 weekly schedule (task 4.4). Owner.
18. Production checks (tasks 6.1 and 6.2), including the repeated V2-1 probe on the production URL, axe-core on each route, and the recorded deployment identifier. Kiro.
19. OD-12-10: owner records the cutover date and sign-off.

### Phase 12B written go (recorded 2026-12-26)

- Approved by: LeonDes7.
- Date: 2026-12-26 UTC (2026-12-25 EST).
- Scope: live 54-week backfill through `v2-weekly.yml`, `operation: backfill`, on branch `v2`, publishing to `v2lake-` releases only, behind the protected environment `v2-publish`.
- Approved budgets: 1,134 Top requests, 1,000 resolution requests, 60 requests per minute across both hosts, 330 minutes maximum run time.

### Readiness for Phase 12B

Status: **ready for one dispatch under the approved budgets. Not ready for chunking (a second dispatch) until blocker B-1 is resolved.**

- **B-1, budget scope (blocks chunking).** The budgets are per dispatch in the code, not totals across dispatches. `Session.counts` starts as `Counts()` on each run, and `restore()` does not restore it. The Spec 08 test shows this: after a 15-request first run, the resumed run reports 363 Top requests, not 378. `collect()` re-requests any day whose status is not `stored`, so a later chunk can repeat missing days and exceed the approved totals. A single complete run needs about 378 Top requests plus about 882 resolution requests (provisional, Spec 08), which fits the totals. Options: (A) the owner accepts per-dispatch caps and a maximum number of dispatches in writing; (B) persist cumulative counters in the checkpoint and restore them on resume, with a test, committed on `v2` with CI green before any second dispatch. Recommendation: B. This needs your authorization to commit, because I cannot commit.
- **C-1, first dispatch.** Set `WIKITRENDS_V2__ENABLED` to `1` immediately before the dispatch, and back to unset or `0` after the run. The publish job checks it, and leaving it set lets any later dispatch publish. Owner.
- **C-2, approval.** Approve the `v2-publish` environment review when the run waits for it. Each dispatch needs its own approval. Owner.
- **C-3, open points.** The item behind the $4.20 metered usage, and the environment and date of `9614b224`. Neither blocks the first dispatch. Owner.
- **Procedure after the first dispatch.** Kiro reads the run record in the job summary (requests, retries, stored, missing, rejected, weeks published, reason, snapshot identifier), runs the Spec 09 checks over all 54 weeks, and reports before any second dispatch.

### Verified results: backfill run #1 and snapshot `v2lake-20261226T033419Z-30be1b` (recorded 2026-12-26)

Verified through the GitHub API and an independent read-only restore. The restore used the release download URLs and checked every blob's SHA-256 and size against the manifest. It did not use the snapshot backend, because the unauthenticated REST quota was exhausted by the first attempt (0 of 60 remaining, reset 04:48:55 UTC). No release, tag, or workflow was changed. The temporary directory was removed.

- Run: `V2 weekly and backfill #1`, id `51889127317`, `workflow_dispatch`, branch `v2`, commit `74c4d77`, conclusion success. Started 03:16:02 UTC, updated 03:42:24 UTC.
- Jobs: `verify (ubuntu-latest)` and `verify (windows-latest)` succeeded. `publish` succeeded after environment approval, 03:21:40 to 03:42:23 UTC.
- Release: `v2lake-20261226T033419Z-30be1b`, published 03:42:19 UTC, targeting `74c4d77`, not a draft, 650 assets (40,864,288 bytes). The asset total includes the manifest and blobs. This is the only `v2lake-` release.
- Manifest: 649 files, 40,734,429 bytes, `git_sha` `74c4d77`, no parent. All 649 blobs are stored in this snapshot. This equals the run's `bytes_published`.
- Restored read-only into an empty temporary directory: 649 files, 40,734,429 bytes, every path re-read and matched.
- Checks over all 54 weeks (`verify()`, Spec 09): index lists 54 weeks; history 54 boards; latest published week `2026-12-14` (the latest final week at run time). Silver: 54 Parquet and 54 JSON partitions, all checks pass. Gold: 54 Parquet and 54 JSON, all checks pass. S1 to S3, G1 to G4, silver and gold JSON equivalence: all pass.
- Week status: 51 complete, 3 incomplete, 0 withheld. Records: 54,000 (1,000 per week).
- Incomplete weeks and missing dates: `2026-04-20` (missing `2026-04-26`); `2026-11-02` (missing `2026-11-04`, `2026-11-05`); `2026-11-09` (missing `2026-11-12`). Matches `days_missing: 4`. These weeks are final, so the missing days are not retried.
- Days: 374 stored, 4 missing, 0 rejected (378 in total).
- Requests: Top 386 of 1,134 (8 retries). Resolution 358 of 1,000.
- Resolution: 53,984 resolved rows, 16 unresolved (flagged `unresolved`).
- Movement: rising 12,929; falling 16,823; steady 150; returning 7,869; new 14,041; unknown 2,188. Flags: `previous_week_unavailable` 1,000; `shared_page` 391; `single_day` 2,113; `unresolved` 16. Streaks censored: 8,063 rows.
- Ranks: consecutive from 1 in all 54 weeks.
- Environment and variables: the owner reports that `WIKITRENDS_V2__ENABLED` was reset to 0 or unset after the run. This was not verified through the API, because variables need sign-in.
- `v2-weekly.yml` is also present on `main` (owner-added, blob identical to `v2`). It is inert there, because its `refs/heads/v2` guards do not match. V1 workflows (`backfill.yml`, `ci.yml`, `ingest-daily.yml`, `study.yml`) have blob IDs identical to `f2f50ce`.

### OD-12-11 implementation and offline verification (2026-12-26 UTC)

- Tasks 5.1–5.3 implemented on `v2` from `74c4d77`. The manual workflow and restore command are documented in [the design](design.md#od-12-11-preview-safeguards). Builds with missing input, a V1 tag or a malformed V2 index failed. A restored synthetic snapshot built 26 pages and passed the workflow's CSP and route checks. The flag-off build matched all 44 files from the base.
- Task 7.1 passed offline in `pipeline/tests/test_weekly_restore.py`. Two synthetic V2 releases were published to local storage. The pinned restore matched every older manifest digest even with a newer release present. Rolling back the fixture store revoked the newer release. A fresh default restore reproduced the complete earlier path-to-digest map. The test used the V2 store API directly because the generic CLI defaults to V1.
- The mocked GitHub CLI test observed GET requests only. Separate tests rejected bad IDs, wrong store prefixes, a missing snapshot, revoked releases, occupied output, truncation and same-size corruption.
- No live restore, rollback or deployment was performed for this change. Task 5.4 and the site rehearsal remain open. The checklist below describes the original sequence.

### Gated V2 Pages deploy path and rehearsals before cutover

Ordered. Each step is gated and stays out of production until cutover.

1. Write `v2-deploy.yml` on `v2` only. `workflow_dispatch` only, no schedule, a protected environment with the owner as reviewer. Input: a `v2lake-` snapshot id, validated by pattern. It restores that snapshot read-only into a directory, using the read-only `wikitrends.weekly.restore` entry point. Then it builds with `WIKITRENDS_V2_UI=1` and `WIKITRENDS_V2_SNAPSHOT` set to that directory.
2. Deploy only as a preview. `wrangler pages deploy dist --project-name wikitrends --branch v2-preview` creates a non-production deployment in the existing project and does not replace Production. Before cutover, no deploy may use the production branch.
3. Preview checks: `_headers` `connect-src` equals `'self' https://wikimedia.org https://en.wikipedia.org` (task 5.3); HTTP 200 on `/`, `/weekly/`, `/weekly/methodology/`, `/article/` and each week page; the flag-off build stays identical to `main`; axe-core on the V2 routes; the snapshot guard rejects a non-`v2lake-` id (task 5.2). Record the deployment id, git SHA and snapshot id.
4. Rollback rehearsal, data. Only one `v2lake-` snapshot exists, so `snapshot rollback --to <previous>` has no live target. Rehearse offline with two fixture snapshots and a restore comparison (Property 28). A live data rollback needs a second published revision, and that needs owner approval.
5. Rollback rehearsal, site. Rebuild build `0996cea` from Git into a preview deployment to show it reproduces the V1 site. Do not roll back Production during the rehearsal. Re-verify that `959389f4` stays listed (task 7.2).
6. Stop and report to the owner before cutover. Cutover needs the owner's approval of the merge to `main`, the disabling of the V1 schedule, the enabling of the V2 weekly schedule and the daily monitor schedule (OD-12-12), and the update of the `refs/heads/v2` guards (gate 16).

### Verified preview deployment (recorded 2026-12-26)

- Workflow `V2 Pages preview` (`v2-deploy.yml`), run `51904015667`, branch `v2`, commit `cc63ce0`, conclusion success. Job 05:39:02 to 05:42:34 UTC. Every step succeeded.
- Snapshot `v2lake-20261226T033419Z-30be1b`, restored and verified by `wikitrends.weekly.restore`.
- Preview `https://14ce7fe3.wikitrends.pages.dev`. Deployment ID prefix `14ce7fe3`. The full UUID is still to be recorded from the job summary.
- Routes on the preview: `/`, `/weekly/`, `/weekly/methodology/` and `/article/` return 200. All 54 `/weekly/<monday>/` pages return 200. `/data/v2/meta/weeks.json` returns 200, lists 54 weeks, and its latest week is 2026-12-14.
- CSP on the preview: `connect-src 'self' https://wikimedia.org https://en.wikipedia.org`, exact.
- Production `https://wikitrends.pages.dev`: `/` returns 200. `/weekly/` and `/article/` return 404, so V2 is not in production. CSP is `connect-src 'self'`, unchanged. `/data/v1/meta/freshness.json` reports `git_sha` `0996cea9e0f20a44a9b129632d878c7fb877bec3`, `latest_complete_date` 2026-12-24, run `20261225T044214Z-0d1a65`.
- `959389f4`: the owner reports it is active in Production. Dashboard only, so it is not verified here. The served build `0996cea` is consistent with it.
- `v2-deploy.yml` on `main` is byte-identical to `v2`. It is inert on `main` because of its `refs/heads/v2` guard. V1 workflows still match `f2f50ce`.

### Cutover blockers found on 2026-12-26 (must close before final approval)

- **B-1 (code).** `pipeline/src/wikitrends/weekly/operations.py` accepts only `GITHUB_REF=refs/heads/v2` and `GITHUB_EVENT_NAME=workflow_dispatch`. Scheduled weekly and monitor runs, and any run on `main`, stop with `ConfigError`. Needs a code change and tests.
- **B-2 (workflow).** `v2-weekly.yml` defaults `operation` to `verify`. A scheduled run would only verify. Scheduled runs need a weekly mapping.
- **B-3 (workflow).** `v2-deploy.yml` deploys only to `v2-preview`. It has no production mode: `refs/heads/main`, a production branch deploy, the flag, the pinned snapshot, and a production approval.
- **B-4 (owner decision).** `v2-publish` has a required reviewer. A scheduled run that uses it waits for approval every time, so weekly publishing is not unattended. Choose: keep approval (manual weekly publish), or remove the reviewer and keep the `main` branch restriction (unattended publishing).
- **B-5 (owner decision).** `/` is the V1 dashboard, served from V1 data that stops refreshing when the V1 schedule is disabled. `/categories/*` and `/topics/*` must retire under V2-2. Recommended: redirect `/` and those paths to `/weekly/` with a `_redirects` file. The alternative is to leave them stale until phase 5.
- **B-6 (ordering).** A `schedule:` in a workflow on the default branch is active as soon as the commit lands on `main`. Cron lines must come in a separate commit after production checks pass, never inside the merge.

### Final cutover checklist (ordered)

Cutover status, 2026-12-26:

- B1 done: production baseline before cutover was build `0996cea`, owner-reported.
- B2 done (owner): `ingest-daily` and `backfill` disabled in the Actions UI. Both are `disabled_manually` in the API.
- B3 done (owner, verified): `v2` merged into `main` by merge commit `7ca8eb45c0140040fe90f610737f16e45ccf5541` (PR #4, two parents). The only `schedule:` on `main` is in `ingest-daily.yml`, which is disabled.
- B4 done (owner): `WIKITRENDS_V2__ENABLED` is `1`. Owner-reported, not verifiable through the API.
- B5 done (owner, verified): production deploy run `51908852480` on `main`, target `production`, snapshot `v2lake-20261226T033419Z-30be1b`, conclusion success. Full deployment ID `50936f38-d422-438a-82d9-22c437c424f8`, deployment URL `https://50936f38.wikitrends.pages.dev`.
- B6 passed (tasks 6.1 and 6.2). The owner confirmed the previous deployment `959389f4` in the dashboard.
- B-1, B-2 and B-3 closed on `main`, verified: `operations.py` `validate_context` accepts `main` and the `schedule` event. `v2-weekly` maps `schedule` to weekly mode. `v2-deploy` has a production target that checks `production_branch == main`.
- B-4 and B-5 decided by the owner: `v2-publish` allows `main` only, with no required reviewers, so scheduled publishing runs unattended. Redirects to `/weekly/` are live.
- B7 enabled on `main` with owner approval. Weekly publication runs Monday, Tuesday and Thursday at 12:00 UTC (`0 12 * * 1,2,4`). The monitor runs daily at 14:00 UTC (`0 14 * * *`). Keepalive remains manual.
- B8 not started.
- Note: `ingest-daily` is disabled in the UI, not removed from the file. Removing the V1 schedule from the file remains task 8.1 (phase 5).


Phase A, before your approval (all on `v2`, CI green on the commit to merge):

- A1. Implemented B-1, B-2 and B-3 on `v2`. The weekly and monitor guards allow `v2` and `main`. Manual runs default to verification, future scheduled weekly runs to publication. Deploy remains manual with preview as default and production restricted to `main`. B-6 remains in force.
- A2. B-4 remains open with reviewer protection unchanged. B-5 implemented via temporary 302 redirects to `/weekly/` for `/` and the rankings, categories, topics and compare trees in V2 builds only.
- A3. Redeploy the preview from the final commit and repeat the preview checks.

Phase B, after your final approval:

- B1. Record the production baseline: `wikitrends.pages.dev` serves `0996cea`, `959389f4` is listed and active, and the V1 freshness file is unchanged.
- B2. Disable the `ingest-daily` workflow in the Actions UI, which is reversible and changes no file. Confirm no run is queued. Disable `backfill.yml` as well, so a manual V1 backfill cannot overwrite V1 data.
- B3. Merge `v2` into `main` with a merge commit, CI green on the merge. The merge must contain no `schedule:` lines (B-6).
- B4. Set `WIKITRENDS_V2__ENABLED` to `1`. Weekly mode requires it.
- B5. Run the production mode of `v2-deploy` on `main` with snapshot `v2lake-20261226T033419Z-30be1b`, or the latest verified snapshot. Approve the run. Record the full deployment UUID from the job summary.
- B6. Production checks: HTTP 302 from `/` to `/weekly/`, HTTP 200 on `/weekly/`, `/weekly/methodology/`, `/article/` and all 54 week pages. The redirects from B-5 work. The CSP is exactly the V2 list. `/data/v2/meta/weeks.json` is correct. axe-core passes on the V2 routes. Repeat the V2-1 browser probe on the production URL. `959389f4` is still listed as the previous production deployment.
- B7. Only if B6 passes, commit the schedules on `main` (approval needed for that commit): weekly Monday, Tuesday and Thursday at 12:00 UTC, and monitor daily (OD-12-12). `keepalive.yml` stays manual.
- B8. Observe four consecutive green weekly runs (OD-12-8). Track actual scheduled runs separately from CI.

Rollback, if B6 fails:

- R1. In the Pages dashboard, promote `959389f4` back to Production. Deployments are kept for 30 days, plus the 100 most recent and the current Production deployment. Re-verify it is listed on cutover day.
- R2. Revert the cutover merge on `main` without force-pushing. Re-enable `ingest-daily` and `backfill.yml` in the Actions UI. Set `WIKITRENDS_V2__ENABLED` to `0`.
- R3. V1 data is not deleted by any step. V2 data rollback needs a previous `v2lake-` snapshot, which does not exist yet.

## Notes

- Every live step (restore, backfill, deploy, live probe, schedule, rollback, cleanup) needs its own approval and an evidence entry.
- Spec 12 does not authorize cutover. The owner's decision does.
- [Both counts reproduced](restore-reconciliation.md). Each payload matched its digest.

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1.1", "2.1", "4.2"] },
    { "id": 1, "tasks": ["1.2", "2.2", "3.1", "4.1", "5.1", "7.2"] },
    { "id": 2, "tasks": ["2.3", "3.2", "4.3", "5.2", "5.3", "10.1"] },
    { "id": 3, "tasks": ["3.3", "5.4", "6.1", "7.1"] },
    { "id": 4, "tasks": ["3.4", "6.2"] },
    { "id": 5, "tasks": ["4.4", "8.1"] },
    { "id": 6, "tasks": ["8.2", "9.1"] },
    { "id": 7, "tasks": ["9.2"] }
  ]
}
```
