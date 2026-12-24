# Storage Lifecycle, Retention and Recovery

Status: implemented in Spec 01 (`wikitrends.snapshots`). Owner decision 2026-12-24: GitHub
Releases now, designed for a straightforward move to Cloudflare R2.

## 1. Where data lives

| Tier                             | Location                                                               | Lifetime                                                     | Source of truth?                |
| -------------------------------- | ---------------------------------------------------------------------- | ------------------------------------------------------------ | ------------------------------- |
| Wikimedia originals (dumps, API) | Wikimedia servers                                                      | Wikimedia keeps historical dumps (listing goes back to 2011) | Yes, for raw data               |
| Working lake                     | `.lake/` on the machine or CI runner running the pipeline              | One run (CI) or until deleted (local)                        | No, it is a cache               |
| Snapshots                        | GitHub Releases tagged `lake-<snapshot_id>` (local dev: `.snapshots/`) | Retention policy below                                       | Yes, for everything we derived  |
| Published site data              | Cloudflare Pages deployment (Spec 05/12)                               | Pages keeps deployment history for rollback                  | No, it is regenerated from gold |

A CI run is: **restore latest valid snapshot → run steps → validate → publish new snapshot**.

## 2. What is stored, and what is never stored

| Data                                                                | Stored in snapshots?                     | Rationale                                                                                                |
| ------------------------------------------------------------------- | ---------------------------------------- | -------------------------------------------------------------------------------------------------------- |
| Raw daily dump files (`pageviews-YYYYMMDD-user.bz2`, ~500 MB each)  | **Never**                                | Immutable at a stable Wikimedia URL; streamed and filtered on the fly                                    |
| Dump provenance (`_source.json`: URL, size, SHA-256, Last-Modified)   | Yes, forever                             | Makes every extract reproducible and verifiable                                                          |
| Bronze dump extracts (tracked titles + top-N, ~0.5 MB/day estimate) | Yes; rolling 30 days in the working lake | Fast replay of recent days; older days are re-derivable from Wikimedia                                   |
| Bronze API responses (NDJSON.gz)                                    | Yes, forever                             | Small; some API history (for example, top-list gaps that later resolve) cannot be re-fetched identically |
| Silver and gold Parquet                                             | Yes                                      | Expensive to rebuild from scratch (hours of rate-limited backfill)                                       |
| Ops records (runs, request log, gap ledger, DQ results)             | Yes, forever                             | Audit trail and benchmark history                                                                        |

The 30-day window for bronze dump extracts is applied by the pipeline in Spec 02 (it deletes
extracts older than 30 days from the working lake before publishing). Older snapshots keep the
extracts they had until those snapshots expire.

## 3. Snapshot format

- `manifest.json`: schema version, snapshot id, creation time, run id, git sha, parent id, and
  for every file its lake path, size, SHA-256 and `stored_in` (the snapshot that holds the bytes).
- Content blobs named `<sha256>.blob`. Paths cannot be asset names because GitHub renames assets
  containing characters such as `=`.
- **Deduplication:** a file whose content already exists in the parent snapshot is not uploaded
  again; the manifest points at the older release. In a measured run of 200 files with 10 changed,
  the second publish uploaded 10 blobs and reused 190 (docs/benchmarks/README.md).
- Release body carries a machine-readable status: `draft`, `valid`, `revoked`, `pruned`.

## 4. Atomic publication

1. Hash every file; resolve the parent (newest `valid` snapshot) and reuse its blobs.
2. Check limits before creating anything: each asset under 2 GiB, at most 1,000 assets per release
   (GitHub limits, verified in GitHub docs 2026-12-24).
3. Create a **draft** release, upload new blobs and the manifest.
4. Verify every expected asset exists with the right size (and SHA-256 digest where GitHub
   reports one).
5. **Commit:** one update sets `draft=false` and `status=valid`.

Until step 5 succeeds, the previous snapshot remains the latest valid one, so a failed or partial
run never replaces a valid dataset. A failed draft stays visible for 7 days for debugging and
then expires.

## 5. Retention policy (defaults in `config/pipeline.yaml → retention`)

| Rule                                                                              | Default |
| --------------------------------------------------------------------------------- | ------- |
| Keep every valid snapshot from the last N days                                    | 14      |
| Keep the newest valid snapshot of each of the last N calendar months              | 12      |
| Keep the newest valid snapshot of every year                                      | on      |
| Always keep at least the N newest valid snapshots                                 | 3       |
| Delete drafts and revoked snapshots whose last status change is older than N days | 7       |

**Blob garbage collection:** a release that is not kept is deleted only if no kept snapshot
references a blob inside it. Otherwise it becomes `pruned`: its manifest and unreferenced blobs
are deleted and the referenced blobs stay. A property-based test checks that no referenced blob is
ever scheduled for deletion.

Run `wikitrends snapshot prune` for a dry run and `--apply` to delete. Spec 12 schedules it weekly.

Expected footprint: daily snapshots mostly reuse unchanged partitions. With the policy above
about 30 snapshots are kept at any time, and the storage used is roughly the current lake size
plus the changed partitions of the retained snapshots. That is an estimate; the snapshot
publish counters (`snapshot_bytes_total`, `bytes_uploaded`) record the real numbers each run.

## 6. Recovery scenarios

| Scenario                                                  | Recovery                                                                                                                                                                                               |
| --------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| CI runner lost mid-run                                    | Nothing to do: the next run restores the latest valid snapshot. The draft expires                                                                                                                      |
| Bad data published (passed validation, later found wrong) | `wikitrends snapshot rollback --to <id> --yes`; newer snapshots become `revoked`; fix; republish                                                                                                       |
| Rolled back by mistake                                    | Roll back to the revoked snapshot; it is re-validated                                                                                                                                                  |
| Blob corrupted or tampered                                | Restore fails with an integrity error (SHA-256 mismatch) and writes nothing; restore an older snapshot or rebuild the affected partitions                                                              |
| All snapshots lost                                        | Rebuild from Wikimedia: per-article/top backfill (hours, rate-limited) plus dump re-download for recent days. Ops history before the loss is gone, so keep an offline copy of yearly snapshots (below) |
| GitHub unavailable                                        | Pipeline fails before publish; the site keeps serving the last deployment                                                                                                                              |

Offline copy (recommended, manual, quarterly): `wikitrends snapshot restore --id <yearly id>` to a
local disk. This costs nothing and protects against losing the GitHub account.

Runbook with exact commands: [runbooks/snapshots.md](runbooks/snapshots.md).

## 7. Migrating to Cloudflare R2

The backend interface (`wikitrends.snapshots.backend.SnapshotBackend`) has nine release-like
primitives. An R2 backend maps them to object keys:

| Primitive                         | R2 implementation                                   |
| --------------------------------- | --------------------------------------------------- |
| create/update/list release        | `releases/<tag>/release.json` (put/get/list prefix) |
| upload/download/list/delete asset | `releases/<tag>/assets/<name>`                      |
| delete release                    | delete the prefix                                   |

Publish, restore, rollback, retention and GC are unchanged. Migration: implement the backend,
run the shared contract test suite against it (with an S3 fake), restore the latest valid
snapshot from GitHub and publish it to R2. Older GitHub snapshots stay where they are as an
archive until they expire; a dedicated copy command can be added if their history must move too. R2 needs owner approval because enabling it
may require a payment method on file (expected cost $0 within the 10 GB free tier).

## Partial restores and monthly compaction

On a daily run that processes dates, restore closed-month inputs and any prior monthly
batch before merging. The bronze index must point to the new one-based line numbers.
Pass superseded paths and expired objects in `delete_paths` when publishing with
carry-forward. Otherwise a missing local file survives through the parent manifest.
Local replacements take precedence. Ordinary publication still defaults to a full snapshot.

Keep dump sidecars even after the default 30-day extract window. Rejected files also
expire after 30 days. Retention applies to the new manifest. Existing snapshots keep
their referenced blobs until snapshot pruning makes those blobs unreachable.
