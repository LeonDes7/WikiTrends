# Runbook: Snapshots (restore, rollback, prune)

All commands run from `pipeline/` (`uv run wikitrends ...`). Output is JSON on stdout; logs are
JSON lines on stderr.

## Configure the GitHub backend

```bash
export WIKITRENDS_SNAPSHOTS__BACKEND=github_release
export WIKITRENDS_SNAPSHOTS__GITHUB_REPO=<owner>/wikitrends
export GITHUB_TOKEN=<token>   # publishing needs contents:write; restore of a public repo needs read
```

In GitHub Actions, `GITHUB_TOKEN` is provided automatically. Grant `contents: write` only to the
job that publishes.

## Inspect

```bash
uv run wikitrends status            # lake size by layer, snapshot counts, latest valid
uv run wikitrends snapshot list     # every snapshot with status
```

## Restore

```bash
uv run wikitrends snapshot restore                      # latest valid
uv run wikitrends snapshot restore --id <snapshot_id>   # a specific valid snapshot
uv run wikitrends snapshot restore --prefix gold/       # only part of the lake
```

Every file is SHA-256 verified. Files that already match are skipped, so re-running is cheap.

## Roll back bad data

1. Find the last good snapshot: `uv run wikitrends snapshot list`.
2. `uv run wikitrends snapshot rollback --to <good_id> --yes`
3. Snapshots newer than `<good_id>` become `revoked` and are never restored by default.
4. Redeploy the site from the good snapshot (Spec 06 adds a one-command redeploy).
5. Fix the cause, then let the next run publish a new snapshot on top of `<good_id>`.

To undo a rollback, roll back to the revoked snapshot; it becomes valid again.

## Prune

```bash
uv run wikitrends snapshot prune          # dry run: prints what would be kept/deleted and why
uv run wikitrends snapshot prune --apply  # delete
```

## Do not

- Edit or delete `lake-*` releases in the GitHub UI. Status lives in the release body and blobs
  may be referenced by newer snapshots.
- Publish from two places at once. CI uses a concurrency group; locally, publish only with the
  local backend.
