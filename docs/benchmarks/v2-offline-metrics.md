# V2 offline engineering metrics

Run from the repository root with the existing Python 3.12 environment.
The reporter neither downloads data nor calls the weekly ingestion command.
Use a trusted local cache with these filenames.

- Each release tag `v2lake-<id>` needs a manifest named `<id>.json`.
- Store each child blob under its bare SHA-256 digest. Include inherited blobs.
- For a comparison, include the immediate parent manifest and its Bronze blobs.
  A single-snapshot report needs neither.
- Set the measurement date explicitly for a reproducible historical report.
  The default is today's UTC date. Choose fresh output paths outside the cache.

Example using PowerShell variables for your local evidence and tags

```powershell
uv --project pipeline run --offline python -m wikitrends.metrics_report `
  --cache-dir $cache --child-release $child --parent-release $parent `
  --measurement-date $date --out-json $json --out-md $markdown
```

The command verifies manifest identities, content lengths and SHA-256 digests,
then runs the existing weekly verifier on the child. Manifest hashes in the
report identify the supplied inputs. Independently authenticate the manifests
before making production claims. The reporter cannot establish provenance
from local filenames alone.

## Reading schema version 1

The Pydantic contract is `wikitrends.metrics_report.Report`. Use
`Report.model_json_schema()` for its machine-readable definition.
Coverage spans the earliest through latest Bronze record, including interior
gaps. Only stored daily Top lists contribute rows. Recovery requires a parent
gap that is stored inside the child's window. Gold metrics describe published
Parquet boards before web filtering. Raw weeks and Gold partitions have
different denominators. Never add counts across layers or snapshots.

File reuse requires identical paths, hashes, lengths and storage origins.
The byte denominator sums logical child manifest entries. New blob bytes
count distinct hashes physically assigned to the child. Renames and duplicate
content can make these measures noncomplementary. Neither includes manifest
overhead. Report a single transition separately from synthetic benchmarks.

## Optional evidence

Repeat `--junit-xml` for distinct, non-overlapping UTF-8 JUnit test reports.
Cases with errors, failures or skips do not count as passing.
`--job-evidence` accepts a sanitized JSON object keyed by numeric job ID,
with values matching `PublishJob` or `DeployJob` in the module. Never pass
raw logs. If the cache includes `v2-weekly.json` or `v2-deploy.json`
Actions run listings, include the corresponding `<run-id>.json` job lists.
Use complete run listings and matching job evidence for the same period.
Workflow outcomes cover the supplied runs. Deployment rates cover matched
job IDs only. Operation counters can overlap snapshot history.

Omitted evidence is reported as null with a reason. Missing required files,
malformed evidence and failed verification stop the command. Keep downloaded
blobs, local job evidence and generated reports out of Git.
