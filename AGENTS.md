# Working on WikiTrends

WikiTrends V2 runs in production on Cloudflare Pages. Start from current
`origin/main`, use a focused branch and submit changes through a pull request.
Keep local work separate from generated fixtures. Read the scoped runbook
before touching a workflow, snapshot or deployment.

**Standing approval (owner, 2026-12-24):** agents may proceed without asking, including starting
specs, committing, pushing, creating repositories and deploying to free tiers, and report what
they did afterwards. Still never, without asking first:

- spend money, enter billing information or enable a paid plan (target remains $0/month);
- publish personal data (e.g. the owner's personal e-mail in commit metadata);
- delete, force-push or overwrite anything the agent did not create;
- continue when something unexpected appears (wrong account or target, a charge, a policy warning).

## System boundaries

- `pipeline/src/wikitrends/weekly/` owns weekly discovery, ranking, checkpoints
  and validation. Check [architecture](ARCHITECTURE.md), [sources](DATA_SOURCES.md),
  [methodology](METHODOLOGY.md) and [contracts](DATA_DICTIONARY.md) before edits.
- GitHub Releases hold immutable snapshot data. V2 uses `v2lake-`, V1 uses
  `lake-`. Publish through `SnapshotStore.publish` after the quality gate.
  Preserve referenced blobs, backups and recovery paths. See [retention](docs/storage-lifecycle.md)
  and [snapshot recovery](docs/runbooks/snapshots.md).
- `web/` builds static Astro pages with React islands. V2 needs
  `WIKITRENDS_V2_UI=1` and a verified `WIKITRENDS_V2_SNAPSHOT`. The build
  applies audience rules before recalculating public rankings. Keep the flag-off
  routes and V1 dbt models for regression tests and rollback.
- Scheduled ingestion on main calls the protected deployment workflow only
  for changed publications. Keep the [deployment gates](docs/runbooks/automatic-publication.md),
  environment protections, manual recovery and monitoring intact.

## Engineering rules

- Preserve gaps and observed counts. Never invent statistics or benchmarks.
  Follow the [product](docs/guidelines/product.md) and [data](docs/guidelines/data-policy.md)
  policies. Do not copy Wikipedia article text.
- Use the configured rate-limited pipeline client with its contact User-Agent.
  Browser lookups use the shared paced GET client and audited CSP hosts only.
  Tests use fakes and intercepted responses. Never contact live services in CI tests.
- Never commit secrets or introduce paid infrastructure or AI services without
  approval. Explain each new dependency in the PR. Follow [conventions](docs/guidelines/conventions.md).
- Check [current work](ROADMAP.md) and any active spec. Follow its task order
  and document deviations. Archived plans are historical evidence.

## Verification

Use Python 3.12 with uv in `pipeline/` and Node 24 with Corepack pnpm 12 in
`web/`. Support Windows and Linux. Write UTF-8 without a BOM.
Follow the [setup and checks](README.md#offline-verification) and run
`uv --project pipeline run pre-commit run --all-files` from the root.
For web changes follow the [isolated browser runbook](docs/runbooks/frontend.md)
for both build modes. Never deploy synthetic data. Record commands, results
and any checks that could not run.
