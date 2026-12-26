# Implementation Plan

## Overview

Spec 12 is the migration. Its tasks follow the phases in Spec 07. Coding tasks (new workflows, the restore check, tests) come first. Live steps are separate, manual and approved one at a time. OD-12-1 through OD-12-9 are approved. OD-12-10 remains TBD.

## Tasks

- [ ] 1. Owner gates
  - [x] 1.1 Record the OD-12-1 decision (browser-direct lookups, V2-1) in Spec 07 and in this spec
    - _Requirements: 1.1_
  - [ ] 1.2 Close Spec 07 tasks 1.1, 1.2, 1.3, 3.2 and 4.2, recording the commit, date and evidence for each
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
  - [ ] 3.2 Run the backfill in resumable chunks, each writing a run record to `ops/runs`
    - _Requirements: 3.2, 3.4_
  - [ ] 3.3 Validate the result: the Spec 09 stored-snapshot checks over all 54 weeks, the publish gate, and a comparison of the counts with the provisional estimate
    - _Requirements: 3.3_
  - [ ] 3.4 Write the resume property test, then run a stop-and-resume drill on a chunk
    - **Property 27: Resume equivalence**
    - **Validates: Requirements 3.5**

- [ ] 4. Automation and monitoring
  - [x] 4.1 Add manual `keepalive.yml` and `monitor.yml` for a check of the latest `published_at`, with an issue when it is older than 8 days (OD-12-7)
    - _Requirements: 4.3_
  - [x] 4.2 Add the flagged e2e job to `ci.yml` for the weekly and article suites (OD-12-6)
    - _Requirements: 11.1_
  - [x] 4.3 Add the live publish job to `v2-weekly.yml` with a concurrency group. Do not add a schedule
    - _Requirements: 4.1, 4.2_
  - [ ] 4.4 At phase 3, after the gate closes, add the cron schedule Monday, Tuesday and Thursday at 12:00 UTC
    - _Requirements: 4.1_

- [ ] 5. Deployment with the V2 flag
  - [ ] 5.1 After separate approval, prepare a manual build with `WIKITRENDS_V2_UI=1` and a pinned `WIKITRENDS_V2_SNAPSHOT`, then the Pages deploy (OD-12-4)
    - _Requirements: 5.1_
  - [ ] 5.2 Test that the build fails for a missing, invalid or non-`v2lake-` snapshot
    - _Requirements: 5.2_
  - [ ] 5.3 Test the built `_headers` for the V2 `connect-src` list and no other host
    - _Requirements: 5.3_
  - [ ] 5.4 Rehearse the same build as a preview, then record the deployment identifier, git SHA and snapshot identifier
    - _Requirements: 5.4_

- [ ] 6. Production validation
  - [ ] 6.1 Run the HTTP and freshness checks on the live routes and record the results
    - _Requirements: 6.1, 6.2_
  - [ ] 6.2 Run the browser and axe-core checks on the live URL; run the lookup step only after OD-12-1 is approved
    - _Requirements: 6.3, 6.4_

- [ ] 7. Rollback
  - [ ] 7.1 Rehearse `snapshot rollback --to <id> --yes` on a copy, then restore, and compare the digests
    - **Property 28: Rollback fidelity**
    - **Validates: Requirements 7.2**
  - [ ] 7.2 Write the Pages rollback procedure with the V1 deployment identifier, re-verified before any use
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
