# Wikimedia ingestion

## Before any live run

Leave manual workflows idle until the owner decides the private Actions budget
(D-S1), provides a monitored User-Agent contact (D-S2) and approves snapshot
storage (D-S3). Keep cron disabled. Confirm the backend, latest valid snapshot and
request budget before writing. Run commands from the pipeline directory.
Offline verification uses `uv run pytest` with synthetic fixtures. Leave live flags unset.

## Reconciliation after approval

Benchmark a single approved day first. Record actual time, bytes and peak memory.
For a local run set WIKITRENDS_LIVE=1 and WIKITRENDS_USER_AGENT__CONTACT to the
approved contact. Run `uv run wikitrends study reconcile`. For the manual workflow,
the repository variables are WIKITRENDS_LIVE, WIKITRENDS_CONTACT and STUDY_APPROVED.
The two approval flags must equal 1. Download study-evidence within three days.

Review sample.yaml, dates.yaml and the pair tables in research/reconcile alongside
docs/benchmarks/dump-api-reconciliation.md. Investigate missing pairs, redirects,
renames and hourly discrepancies. Keep the API default if evidence is incomplete.
After review, record schema_version, primary_daily_source, study_commit, decided_on,
report and measured values in config/source_decision.yaml using the methodology thresholds.

## Seed and backfill after approval

Review config/categories.yaml, then run `uv run wikitrends ingest seed`.
Spot-check 20 topics per category before expanding the workload. For a bounded
window replace START and END with inclusive ISO dates and LIMIT with the request cap.

```sh
uv run wikitrends backfill --source metadata --budget LIMIT
uv run wikitrends backfill --source per_article --from START --to END --budget LIMIT
uv run wikitrends backfill --source top --from START --to END --budget LIMIT
```

Use --project to select a configured project and --topics for a YAML title list.
Resume with the same arguments after a budget stop. Use --refresh only for a
deliberate re-fetch. Check requested, stored, no_data, failed, remaining and gap counts.

## Daily recovery

Run `uv run wikitrends ingest daily` after approval. The first run targets the latest
available date. Later runs handle up to 14 outstanding dates oldest first. Check
ops/ingest_days and repeat for a longer backlog. Use --final-attempt only on the
last attempt for an unavailable dump. Daily processing compacts closed months.

Review persistent_gaps for project and date. After five failures the gap becomes
persistent. Allow the final seven-day retry, then investigate manually. Check dump
coverage before repair. Retry a recovered top date with a one-day top backfill
and verify gap_closed. Keep missing values distinct from zero.

On exit 4 inspect ops/dq_results and bronze/rejected. A rejected date retains the
previous accepted data. Other successful dates and diagnostics can publish. Repair the
cause and rerun. For storage, configuration or unexpected errors, check the latest
valid snapshot before resuming. Never assume the failed operation published.
