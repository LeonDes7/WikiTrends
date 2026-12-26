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

OD-12-1 conditionally approved V2-1 under the production probe and client safeguards in the design. [Both CLI restores](../../../../.kiro/specs/12-operations-production-migration/restore-reconciliation.md) reconcile the file counts at `cfb5011`. Use `WIKITRENDS_V2__ENABLED` and the existing `wikitrends` Pages target. Other cutover gates remain independent.

## Tasks

Historical gate status on 2026-12-25: decisions met and root cause closed. Still open: the restore figures (Phase 3 cutover). Task 3.1 closed 2026-12-25. The deployment ID is recorded (owner-supplied). Spec 08 stays blocked until the two manual items close. Cutover (phase 3) also requires the restore reconciliation for `lake-20261225T045839Z-f85fba`, which is unreconciled: the manifest shows 72 files and 67,613,253 bytes, not the owner's 41 files and 6,131,574 bytes.

- [ ] 1. Close the audit ledger
  - [x] 1.1 Read the failed run log, Actions variables, billing and notification settings
    - Needs signed-in owner or Codex access; record names only, never secret values
    - Baseline confirmed 2026-12-26 from public sources: repository `LeonDes7/WikiTrends` is public, not archived, default branch `main`. Run `51800411481` is a scheduled `ingest-daily` run on `main` at `2fcf81b`. It failed in job `publish` at the step 'Run daily pipeline through validated snapshot publication'. Its annotation is 'Process completed with exit code 4'. The exception text is still owner-supplied, because logs need sign-in.
    - Actions variables referenced by workflows (names only): `WIKITRENDS_LIVE`, `WIKITRENDS_SNAPSHOT_REPO`, `WIKITRENDS_CONTACT`, `WIKITRENDS_DEPLOY`, `WIKITRENDS_SITE_URL`, `CF_PAGES_PROJECT`, `STUDY_APPROVED`, plus `WIKITRENDS_V2__ENABLED` (V2, unset or `0` until approval). The workflows reference seven V1 variables, not the four in the owner summary. Which are set is dashboard-only.
    - Secrets referenced (names only): `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID` (the two Cloudflare secrets), and `WIKITRENDS_SNAPSHOT_TOKEN`.
    - Plan: public repository, so GitHub-hosted standard runners are free and unlimited, with a 6-hour job limit. The V2 publish job uses 330 minutes.
    - Dashboard-only, owner to confirm: spending limit and billing (no paid plan or payment method added); notification settings; which variables are set and their values; that the snapshot token and both Cloudflare secrets exist; the `v2-publish` environment and its protection rules (an unauthenticated read returns 404, so existence is unverified).
    - Owner confirmation 2026-12-26 (owner's readings, names and non-secret values only):
      - Repository variables set: `WIKITRENDS_CONTACT` = `https://github.com/LeonDes7/WikiTrends`; `WIKITRENDS_LIVE` = `1`; `WIKITRENDS_SITE_URL` = `https://wikitrends.pages.dev`; `CF_PAGES_PROJECT` = `wikitrends`; `WIKITRENDS_DEPLOY` = `1`.
      - Unset: `WIKITRENDS_SNAPSHOT_REPO` (the workflows use the same repository), `WIKITRENDS_V2__ENABLED` (unset until Phase 12B starts), and any other optional V1 override.
      - Secrets set: `CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_ACCOUNT_ID`. `WIKITRENDS_SNAPSHOT_TOKEN` is intentionally unset. `ingest-daily.yml` falls back to `github.token` (`secrets.WIKITRENDS_SNAPSHOT_TOKEN || github.token`, line 43 on `main`).
      - Billing: GitHub Free ($0.00 per month) and Copilot Free ($0.00 per month). December 2026 metered usage $4.20, fully covered by included usage. No payment due, no paid plan, $0 spending limit. Failed-run e-mail notifications on.
      - Open point: the owner did not name the item behind the $4.20. Confirm it is not billed Actions usage. Actions on public repositories is free per GitHub's billing documentation. This does not block the checkpoint.
      - Environment `v2-publish`: created, required reviewer `LeonDes7`, self-review allowed, administrator bypass off, deployment branches limited to `v2`.
    - _Requirements: 1.1, 1.2_
  - [x] 1.2 Check the Pages project, build accounting and deployment retention in the dashboard
    - Public limits, checked 2026-12-26 at developers.cloudflare.com/pages/platform/limits: Free plan allows 500 builds per month, one build at a time, a 20-minute build timeout, 20,000 files per site, 25 MiB per file, and 100 custom domains per project. Deployments are kept for 30 days, except the 100 most recent and the current production deployment.
    - Consequence: V1 deployment `959389f4-39bc-4623-aef3-41d64c38e317` stays available for rollback while it is the current production deployment, or among the 100 most recent, or within 30 days. Otherwise Cloudflare deletes it, and rollback must rebuild build `0996cea` from Git.
    - Dashboard-only, owner to confirm: builds and deployments used this month against the 500 limit; whether the `wikitrends` project still lists `959389f4` and its date; the number of deployments per month from `wrangler pages deploy` (the limits page does not say whether direct uploads count as builds); the custom domain count; the plan shown as Free.
    - Owner confirmation 2026-12-26: the `wikitrends` project is on the Free plan, has 0 custom domains, and serves https://wikitrends.pages.dev. Deployment `959389f4` (https://959389f4.wikitrends.pages.dev) is listed and active in Production, dated 2026-12-25 UTC. Usage this month: 0 Git-connected builds, and 2 Direct Upload deployments (`959389f4`, `9614b224`). The owner states that Direct Upload does not count against the 500 Git-builds limit.
    - Open point, not blocking: the owner did not state the environment and date of `9614b224`. Since `959389f4` is the active Production deployment, `9614b224` must be a preview or an older deployment. Confirm before cutover.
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
  - [x] 3.2 Review how the Top endpoint treats automated traffic and redirects in official docs
    - Reviewed 2026-12-26. The AQS changelog (doc.wikimedia.org, analytics-api changelog) has an entry dated 2020-04-29. It adds the `automated` agent type, a heuristic bot filter for the pageviews endpoints, and says it also affects the top metrics because bot-created artifacts are less present. The Top list is therefore not bot-free. Our measured `all-access` list still shows automated-looking titles (DATA_SOURCES 1.4), so V2-4 holds: flag these titles and do not remove them heuristically.
    - The changelog entry dated 2016-03-09 removes the `-` page from top lists, because it flags unknown titles. The `dash` exclusion in Spec 08 matches it.
    - Phabricator T117018 and T120019 report that the top endpoint returns 404 for sparse days and gives no monthly top list. Our measured 404 flapping (DATA_SOURCES 1.4) agrees, and the collector's retry budget and `missing` status cover it.
    - Redirects: no official text found says that redirect traffic is merged into the target in the top list. Measured renames split history (DATA_SOURCES 1.3), so V2 keeps source titles, flags `shared_page`, and does not merge.
    - Limit of this review: the top-endpoint reference page was not reachable at the URL tried, so its own wording was not read. The changelog and tickets are the sources used.
    - Rate limits, also reviewed (2026 policy): unauthenticated requests with a compliant User-Agent and browser requests are allowed 200 per minute. Unidentified clients get 10 per minute. Concurrency should stay at 3 or fewer. Our 60 per minute is within both (see Spec 12 gate 8).
    - _Requirements: 4.1, 6.2_

- [ ] 4. Approve the specification
  - [x] 4.1 Record the owner decisions and category retirement sign-off
    - Logged 2026-12-25 in `design.md` (Decision log), decided under the owner's delegation
    - V2-2 wording supplied by the owner 2026-12-25; no V1 data deletion is authorized yet
    - _Requirements: 3.2, 7.6, 10.4_
  - [x] 4.2 Audit `requirements.md` and `design.md` for agreement after tasks 1-3
    - Confirm each requirement maps to a design section and each property to a test
    - Audited 2026-12-26 against the Spec 08 and Spec 09 code and `config/v2.yaml`. Four disagreements were fixed in these files:
      1. Requirement 3.1 published any seven-day week as complete. The owner-approved 900-article daily gate (2026-12-25) is now stated in the requirement.
      2. The design ranker row named DuckDB and dbt. Spec 08 implements the ranker in Python, and Spec 09 adds a DuckDB SQL cross-check (owner decision D9-2). The row and the architecture diagram now match.
      3. The design storage table named `top_daily` Parquet. The implemented copies are JSON.gz, with Parquet observations added by Spec 09. The row now matches.
      4. The design budget table lacked the whole-backfill caps. Spec 08 caps (Top 1,134, resolution 1,000) are added.
    - Checked and consistent: retention (62 raw weeks; 56 daily days plus 12 monthly snapshots; minimum 4) matches `config/v2.yaml`. The Monday, Tuesday and Thursday schedule matches Spec 08 decision K4. The movement rules match `rank.py`. The 60 per minute pacing matches the client. The DuckDB grain checks now point to Spec 09.
    - _Requirements: 1.3, 6.1, 9.2_

- [x] 5. Checkpoint
  - Confirm every prerequisite above is met before writing Spec 08.
  - Closed 2026-12-26: tasks 1.1 and 1.2 on owner confirmation, and checkpoint 5. Earlier closures: 1.3, 2.x, 3.1, 3.2, 4.1 and 4.2.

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
