# Spec 08 handoff

Weekly discovery and ingestion remain disabled by default in [the V2 settings](../../../../config/v2.yaml).
The owner approved `min_articles_per_day: 900` on 2026-12-25 for complete weeks.

## Review before cutover

- **V2-1 remains open.** Obtain final approval for browser-direct lookups and the
  privacy disclosure. The preview checks are evidence for review. Keep anonymous
  GET requests, `origin=*` on Action API calls and the two audited hosts,
  `wikimedia.org` and `en.wikipedia.org`.
- **Phase 3 snapshot reconciliation is closed.** For `lake-20261225T045839Z-f85fba`, a read-only CLI restore reproduces the full 72 files and 67,613,253 bytes, with every payload matching its SHA-256, and the 41-file, 6,131,574-byte subset from five prefixes. Evidence is in Spec 12 (`restore-reconciliation.md`, commit `74c4d77`).
- Review the implementation differences for tasks 9.1, 10.1 and 11.1. Checkpoints
  start at 29 minutes and the stop at 298 minutes reserves time for final publication.
  The separate entry point is `python -m wikitrends.weekly`. Run metrics use JSON.
- Live backfill, live weekly collection, scheduling and production cutover require
  separate approval. The offline checks use synthetic responses and local snapshots.

## Contract and documentation checks

- **8.1** [Weekly tests](../../../../pipeline/tests/test_weekly.py) compare all four
  [schema files](../../../../schemas/v2/) with generated Pydantic schemas and pin the
  SHA-256 of each sorted JSON representation. Review any contract change before
  updating its schema and fingerprint together.
- **12.2** See the [data dictionary](../../../../DATA_DICTIONARY.md),
  [methodology](../../../../METHODOLOGY.md) and [changelog](../../../../CHANGELOG.md).
- **12.3** Carry the open decisions above into the next review. Passing CI does
  not authorize cutover.
