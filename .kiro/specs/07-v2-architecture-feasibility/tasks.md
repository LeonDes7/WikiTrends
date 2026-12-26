# Implementation Plan

## Overview

Spec 07 has specification, verification and audit tasks only. No V2 code, no production changes
except the separately approved V1 fix in 2.1. Every task records its evidence in `design.md`.

## Prerequisites before Spec 08

Spec 08 must not start until all of these are true:

- Done: V1 CI is green and the scheduled-run failure is explained (tasks 2.1, 2.2)
- Done: tag `v1.0.0` verified on `origin` (task 2.3, tag part)
- Done (owner-supplied, not verified by Kiro): live Cloudflare deployment ID `959389f4-39bc-4623-aef3-41d64c38e317`, build `0996cea`
- Done (2026-12-25): live browser checks on the workers.dev preview passed (task 3.1)
- Done: owner decisions D-S1, D-S2, D-S3 and V2-1 to V2-4 recorded (task 4.1)

## Phase 12A update (2026-12-26 UTC)

OD-12-1 conditionally approved V2-1 under the production probe and client safeguards in the design. [Both CLI restores](../12-operations-production-migration/restore-reconciliation.md) reconcile the file counts at `cfb5011`. Use `WIKITRENDS_V2__ENABLED` and the existing `wikitrends` Pages target. Other cutover gates remain independent.

## Tasks

Historical gate status on 2026-12-25: decisions met and root cause closed. Still open: the restore figures (Phase 3 cutover). Task 3.1 closed 2026-12-25. The deployment ID is recorded (owner-supplied). Spec 08 stays blocked until the two manual items close. Cutover (phase 3) also requires the restore reconciliation for `lake-20261225T045839Z-f85fba`, which is unreconciled: the manifest shows 72 files and 67,613,253 bytes, not the owner's 41 files and 6,131,574 bytes.

- [ ] 1. Close the audit ledger
  - [ ] 1.1 Read the failed run log, Actions variables, billing and notification settings
    - Needs signed-in owner or Codex access; record names only, never secret values
    - _Requirements: 1.1, 1.2_
  - [ ] 1.2 Check the Pages project, build accounting and deployment retention in the dashboard
    - _Requirements: 1.2, 9.1, 9.2_
  - [x] 1.3 Run the web checks at HEAD and a restore of the latest V1 snapshot into an empty folder
    - Windows web checks passed at cfb5011. Ubuntu CI passed in run 51882107013.
    - The 2026-12-26 UTC read-only restores of lake-20261225T045839Z-f85fba reproduced 41 files / 6,131,574 bytes and the full 72 files / 67,613,253 bytes. See the Phase 12A audit above.
    - _Requirements: 1.1, 1.3_

- [ ] 2. Stabilize the V1 baseline
  - [x] 2.1 Fix the failing category test under V1 maintenance
    - Done in `f2f50ce`; CI run `51841786206` passed all seven jobs
    - _Requirements: 10.1_
  - [x] 2.2 Confirm the cause of the exit 4 in run `51800411481`
    - Confirmed from an owner-supplied log excerpt: `DataQualityError: daily ingestion did not complete a date`, exit 4, after the manual run had already published 2026-12-24
    - _Requirements: 1.3_
  - [x] 2.3 Record the live deployment id beside the verified `v1.0.0` tag
    - Tag verified 2026-12-25: annotated, on `origin`, `f2f50ce`, records live build `0996cea`
    - Deployment ID `959389f4-39bc-4623-aef3-41d64c38e317` recorded from the owner; Kiro could not verify it (no Cloudflare access)
    - _Requirements: 10.4_

- [ ] 3. Verify feasibility
  - [x] 3.1 Test per-article and Action API requests from a real browser on the deployed V2 preview
    - Status 2026-12-25: **partially verified**. Owner-supplied results: Headless Chromium 138.0.7204.0 (Linux, Playwright 1.62.0). Corrected per-article check (project `en.wikipedia`) passed without `Api-User-Agent` and failed as expected with it (OPTIONS 405). Production CSP blocked both attempts. Recorded in `design.md` (Live Pages verification).
    - Lookup-host audit done 2026-12-25 on `v2` commit `3e154e5` (`lookup.ts`, `lookup.test.ts`, `_headers`). Hosts are limited to `en.wikipedia.org` and `wikimedia.org`; no custom headers; credentials omitted; redirects rejected; CSP `connect-src` matches. L1 fixed in `29dea50`; L2 and L3 open (see `design.md`).
    - V2 lookup UI preview readiness recorded 2026-12-25 on `v2` `29dea50` (artifact 49 entries, 359,930 bytes; owner-reported 69 of 69 unit and 2 of 2 mocked Playwright tests). Live deployment, deployed CSP enforcement and live lookups are still unverified.
    - Live probe 2026-12-25: `v2.wikitrends.pages.dev` still returns the Cloudflare 404 placeholder with no CSP, so the V2 preview is not deployed. CSP enforcement, live lookup without `Api-User-Agent`, and error panel and retry were not run. V1 production was observed unchanged (build `0996cea`, CSP `connect-src 'self'`). Superseded by the live verification on 2026-12-25.
    - Task 3.1 closed 2026-12-25 by live verification: CSP enforcement, live lookup without `Api-User-Agent`, error panel and retry, external link, navigation, and V1 unchanged at probe time. Home-page caveat recorded.
    - Done: V2 preview deployed at `wikitrends-v2-preview.hingzhang47.workers.dev` from `v2` `29dea50`; live checks recorded in `design.md` (Live preview verification).
    - Use a separate free preview project; never touch the V1 project
    - _Requirements: 7.4, 7.6_
  - [ ] 3.2 Review how the Top endpoint treats automated traffic and redirects in official docs
    - _Requirements: 4.1, 6.2_

- [ ] 4. Approve the specification
  - [x] 4.1 Record the owner decisions and category retirement sign-off
    - Logged 2026-12-25 in `design.md` (Decision log), decided under the owner's delegation
    - V2-2 wording supplied by the owner 2026-12-25; no V1 data deletion is authorized yet
    - _Requirements: 3.2, 7.6, 10.4_
  - [ ] 4.2 Audit `requirements.md` and `design.md` for agreement after tasks 1-3
    - Confirm each requirement maps to a design section and each property to a test
    - _Requirements: 1.3, 6.1, 9.2_

- [ ] 5. Checkpoint
  - Confirm every prerequisite above is met before writing Spec 08.

## Notes

- Spec 08 planning and tasks are excluded from this spec.
- Coding work (schemas, collector, ranker, site) belongs to Spec 08 and later.

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1.1", "1.2", "1.3", "3.2"] },
    { "id": 1, "tasks": ["2.1", "2.2", "3.1"] },
    { "id": 2, "tasks": ["2.3"] },
    { "id": 3, "tasks": ["4.1", "4.2"] },
    { "id": 4, "tasks": ["5"] }
  ]
}
```
