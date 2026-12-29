# V1 restore reconciliation

**OD-12-2 reconciled on 2026-12-26 UTC.** Code at `cfb5011ac930d120e50e7a6eea573fa1c2303f87`, Windows, Python 3.12. The [read-only release](https://github.com/LeonDes7/WikiTrends/releases/tag/lake-20261225T045839Z-f85fba) identifies source commit `0996cea9e0f20a44a9b129632d878c7fb877bec3`. [Machine-readable evidence](restore-audit.json) includes all manifest entries, release assets, measured sizes, SHA-256 values, raw differences and the 31 paths omitted by the narrower restore.

Two separate, initially empty temporary roots were set with `WIKITRENDS_LAKE__ROOT`, using `WIKITRENDS_SNAPSHOTS__BACKEND=github_release` and `WIKITRENDS_SNAPSHOTS__GITHUB_REPO=LeonDes7/WikiTrends`. Both roots were deleted after comparison. Only GitHub reads were performed.

```text
wikitrends snapshot restore --id 20261225T045839Z-f85fba
wikitrends snapshot restore --id 20261225T045839Z-f85fba --prefix state/ --prefix ops/ --prefix bronze/_index/ --prefix bronze/seeds/ --prefix bronze/pageviews_api/
```

| Counted set | Files | Bytes |
|---|---:|---:|
| Full restore, 0 skipped | 72 | 67,613,253 |
| Subset restore, 0 skipped | 41 | 6,131,574 |
| Full directory after CLI recording | 73 | 67,615,712 |
| Subset directory after CLI recording | 42 | 6,134,032 |
| Assets attached to the named release | 14 | 5,329,509 |

Every restored payload matched its manifest path, size and SHA-256. The CLI records each invocation after restoring. The only extra files were `ops/runs/run=20261226T022651Z-cc9031.parquet` (2,459 bytes, full) and `ops/runs/run=20261226T022757Z-041192.parquet` (2,458 bytes, subset). Neither is part of the release. No missing payloads or content mismatches occurred.

## Owner count

The five prefixes used by the unified restore in `pipeline/src/wikitrends/ingest/commands.py` with `include_bronze_api=True` reproduce the reported figures exactly. This establishes a reproducible counting method. The original owner's command was not supplied.

| Prefix | Files | Bytes |
|---|---:|---:|
| state/ | 1 | 12,950 |
| ops/ | 24 | 141,453 |
| bronze/_index/ | 2 | 26,587 |
| bronze/seeds/ | 2 | 32,812 |
| bronze/pageviews_api/ | 12 | 5,917,772 |
| Omitted bronze/wikidata/ | 26 | 56,312,998 |
| Omitted gold/ | 4 | 2,830,497 |
| Omitted silver/ | 1 | 2,338,184 |

The full restore adds 31 files totaling 61,481,679 bytes. Use the unfiltered restore for rollback verification.

## Release accounting

All 14 asset names, sizes and GitHub digests match the separately downloaded manifest and its locally stored blobs. The release holds 13 new blobs (5,313,063 bytes) plus `manifest.json` (16,446 bytes, SHA-256 `5a62d27aa76dfc36b7d00f206c7605065e7b19d3c13c62c5ad470f8067c58aa2`). Deduplication gives 63 distinct payload hashes across 72 logical paths. The manifest's `stored_in` values explain the rest.

| Source release | Logical paths | Logical bytes |
|---|---:|---:|
| lake-20261225T023307Z-6474b8 | 47 | 56,374,297 |
| lake-20261225T025519Z-392b2c | 12 | 5,925,893 |
| lake-20261225T045839Z-f85fba | 13 | 5,313,063 |

Keep all three releases and all other V1 data under OD-12-9. This evidence resolves the counting discrepancy only. Cutover remains gated.
