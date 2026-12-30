# Scheduled V2 Pages publication

## Activation and access

Production automation requires both repository Actions variables
`WIKITRENDS_V2_AUTO_PUBLISH=1` and `WIKITRENDS_V2__ENABLED=1`.
Enable automatic uploads only after approval and merge to main.
Keep `CF_PAGES_PROJECT=wikitrends`, the existing Cloudflare account and token secrets,
and the Pages production branch main. No new service or paid plan is needed.
A changed week uses an additional build on the existing Actions and Pages quotas.

Both live jobs use Settings → Environments → v2-publish. At review this environment
allowed only main and had no required reviewers or wait timer. Required reviewers
or approval rules at either job can stop unattended runs. A timer delays them.
Keep these protections intact. A feature branch cannot rehearse a protected
deployment directly. Restore and build the verified snapshot locally and upload
only to a unique nonproduction Pages branch for pre-merge review.

## Normal operation

Monday, Tuesday and Thursday at 12:00 UTC, successful scheduled weekly ingestion on
main hands the final snapshot ID and producer run ID to v2-deploy.yml. Manual
ingestion and checkpoints without published weeks do not trigger deployment.
The workflow restores that exact release, verifies provenance and blobs, validates
the lake, builds with audience filtering and checks routes, redirects and CSP.
Asset budgets and public JSON reconciliation must both pass before upload.

Manual and automatic production runs share one Pages lock. Under the lock, check
the current main SHA and immutable active Pages deployment. Require 54 consecutive
weeks, no withheld weeks, valid filtered rankings and no revision regression.
The three already incomplete historical weeks can age out unchanged. New and
revised weeks must be complete. Automatic changes must come from this producer.
An unchanged revision or a revision changing only publication metadata needs no
upload. Manual production can also release a new frontend SHA with unchanged data.

## Verify operation

Check both repository variables and confirm v2-weekly.yml and v2-deploy.yml
are active on main. This confirms activation only. For end-to-end evidence,
inspect the next scheduled run with changed data. Match its snapshot ID and
commit to the deployment summary, confirm the Pages deployment ID is active
and compare the live /data/v2/meta/weeks.json with the published archive.
A skipped upload on unchanged data verifies only the no-change path.
The 14:00 UTC monitor alerts on snapshots older than eight days. It does
not verify which deployment is live.

## Read pipeline health

After merge, the first V2.1 Pages deployment can use a pre-telemetry
snapshot. Merge alone does not trigger an upload. Check `/weekly/health/`
and `/data/v2/meta/health.json` against the pinned release.

| Source mode | Interpretation and action |
| --- | --- |
| `snapshot_only` | No ledger. Verify the publication time and board coverage. The next scheduled or manual `v2-weekly.yml` run publishing or revising a board normally starts the ledger. Deploy that snapshot to expose it. |
| `ledger_and_snapshot` | Read retained checkpoint history alongside public coverage. Check Actions separately for final outcomes and failed attempts. |
| `ledger_degraded` | The ledger could not be read safely. Inspect the restore and reporting warnings. Unavailable metrics have no measured value. |

The static report cannot detect a new outage independently. Check the exact
UTC publication time if the device clock or JavaScript warning is unreliable.
For failed runs open Actions → weekly run → Artifacts and download
`weekly-telemetry-<run_id>-<attempt>`. Inspect the JSON from
`ops/runs/<run_id>.json` for `reason`, quality checks, retries and timings.
If reporting failed or 90 days elapsed, use available job logs and the run
conclusion. Keep artifacts private.

## Scheduler inactivity

GitHub can disable public repository schedules after 60 days without activity.
At 45 days since the last repository push, the daily monitor warns without
blocking. Run `keepalive.yml` manually on main to check both workflow states
and push age. It creates no dummy commits. The monitor shares the Actions
scheduler, so use an external reminder or manual check after about 45 quiet days.

**One-minute re-enable check**

1. Open Actions and select each of `v2-weekly.yml` and `monitor.yml`.
   Choose **Enable workflow** for each disabled schedule.
2. Run the manual keepalive on main and confirm both states are active.
   Check the next scheduled runs separately. Enabling does not replay missed runs.
3. For `stale_publication`, investigate the last valid publication older
   than eight days. For `monitor_error`, verify runner setup, release access,
   restore integrity and timestamp parsing before drawing freshness conclusions.

## Failure and recovery

- **Timeout** · Preserve the forced checkpoint. Confirm its snapshot ID and
  any partial publication status. Resume the same operation from verified
  state, reusing stored days. Follow [scheduled gap repair](#scheduled-gap-repair)
  for incomplete weeks. A partial run cannot authorize a deployment.
- **Corrupt blob** · Stop promotion on digest or length mismatch. Identify
  the referenced release, including inherited blobs. Preserve evidence and
  restore a known-good pinned `v2lake-*` into a fresh directory. Verify the
  manifest, partitions and preview before retrying. Never bypass revision
  checks to publish an older archive. For immediate rollback use Pages below.

Check the scheduled run and the GitHub issue **V2 scheduled publication failed**.
The daily monitor still tracks snapshot freshness. Review cancellations and
pending approvals in Actions directly. Do not assume a later no-op will repair
a failed upload. Compare the live week index with the candidate and check the
Pages deployment ID first. Retry a failed deployment on current main or dispatch
v2-deploy.yml on main with the exact validated v2lake- ID, preview first, then
production. Investigate gaps greater than one week before recovering.

To pause automatic uploads unset only the auto-publish variable and check for
in-flight jobs. For rollback use Cloudflare Pages → wikitrends → Deployments and
roll back to the previous healthy production deployment recorded in the run
summary. Verify /weekly/, the archive and article lookup. Keep all historical
snapshots and deployments. Resolve the failure before resuming automation.

## Private previews and production verification

Leave preview protection on. No Access service token is needed. Production
uploads include a SHA-256 manifest of the public weekly index and boards.
The Pages commit message holds the manifest digest. The gate reads only
from https://wikitrends.pages.dev and rejects redirects and checksum mismatches.
It rechecks the active deployment identity before uploading. Avoid concurrent
dashboard changes because the final check and upload are separate operations.

For the first rollout from d7a7c901, manually publish the same verified snapshot
(v2lake-20261226T033419Z-30be1b) on main. Only that legacy deployment has a
pinned index. It cannot supply authenticated revised boards. After publishing,
check the Pages commit message starts with wikitrends-v2- and repeat the same
run to verify an unchanged decision. On mismatch check Pages metadata, caching
and the active release. Do not relax validation. Rolling back to other legacy
deployments requires a separately reviewed pin before publishing again.

## Scheduled gap repair

On scheduled main runs, advance at most one week beyond the latest saved
leaderboard. A new week waits for seven stored days. Until then the existing
archive stays online and collected days are checkpointed. A persistent gap
can delay subsequent weeks. Investigate freshness alerts rather than skipping
a week or disabling the Pages checks.

After regular collection, retry one retained incomplete week, preferring the
least recently attempted gaps. Each missing daily top list gets one attempt
per run (at most two dates for a published 5/7 or 6/7 week). Valid days are
reused across runs. Look for "Checking incomplete week", "Still incomplete",
"Skipping repair" or "Repaired" in the ingestion log. Missing or undersized
previously published inputs require investigation. A short replacement with
fewer than 900 rows is rejected. Do not substitute bulk dumps without the
reconciliation required by METHODOLOGY.md.

Only a complete repair goes through the existing ranking, validation,
revision and deployment handoff. The public build recalculates movement and
streaks in date order. A repair-only run can deploy without advancing the
latest week. Check the revised week in the Pages archive for seven observed
dates and no missing dates. A partial recovery alone produces no upload.
Manual operations keep their existing behavior. To pause scheduled ingestion
and repair together, set WIKITRENDS_V2__ENABLED to 0.
