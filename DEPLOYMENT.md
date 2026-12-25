# Phase 6B launch checklist

**Nothing is deployed.** Live ingestion and deployment are separate opt-ins. Leave both
unset until the owner approves the corresponding step. Workflows are manual. The target
is a free `*.pages.dev` site with no custom domain or paid services.

## 1. Owner approvals

- [ ] D-S1. Confirm repository visibility, available Actions minutes and a safe frequency
  for the measured workload. Keep spending disabled.
- [ ] D-S2. Approve a working public contact for the Wikimedia User-Agent. Confirm the
  URL is reachable without access to a private repository.
- [ ] D-S3. Choose the snapshot repository and confirm access. An unset override uses the
  workflow repository. For a separate repository grant a dedicated token access only
  to its release contents. Verify the target before writing.
- [ ] Review all 14 category mappings and manual additions. Verify Wikidata classes and
  caps and record actual verification in `config/categories.yaml`. Keep dump use and
  discovery disabled for v1.

## 2. Provision and configure

After approval create a free Cloudflare Pages direct-upload project with production branch
`main`. Confirm the assigned HTTPS origin, account and project. Avoid a second automatic
Git integration. Configure these in Actions settings.

| Name | Kind | Use |
|---|---|---|
| WIKITRENDS_CONTACT | Variable | Approved public contact mapped to WIKITRENDS_USER_AGENT__CONTACT |
| WIKITRENDS_LIVE | Variable | Set to 1 for approved manual runs on main |
| WIKITRENDS_SNAPSHOT_REPO | Variable | Optional owner/repository override for daily and backfill |
| WIKITRENDS_SNAPSHOT_TOKEN | Secret | Optional contents-write token for the chosen snapshot repository |
| GITHUB_TOKEN | Built in | Job token used when the snapshot token is absent |
| WIKITRENDS_DEPLOY | Variable | Set to 1 only for approved builds and uploads |
| WIKITRENDS_SITE_URL | Variable | Canonical HTTPS Pages origin for SEO and sitemap |
| CF_PAGES_PROJECT | Variable | Exact direct-upload project name |
| CLOUDFLARE_ACCOUNT_ID | Secret | Account containing the approved project |
| CLOUDFLARE_API_TOKEN | Secret | Restricted Pages edit credential for that account |

Deployment credentials are scoped to the upload step. Configure GitHub Actions failed-run
email notifications and verify delivery with the owner. No monitoring service is required.

## 3. First data load

1. Use a fresh isolated checkout with an empty working lake. From `pipeline/` install
   locked dependencies. Set local environment variables `WIKITRENDS_LIVE=1` and
   `WIKITRENDS_USER_AGENT__CONTACT` to D-S2. Run `uv run wikitrends config validate --require-contact`.
2. After live smoke approval run `uv run pytest -m live tests/live/test_endpoints.py`.
   This includes a dump HEAD probe. Stop on policy warnings, unexpected responses or charges.
   No dump download or reconciliation study is needed.
3. Set `WIKITRENDS_SNAPSHOTS__BACKEND=github_release`, explicitly set
   `WIKITRENDS_SNAPSHOTS__GITHUB_REPO` to D-S3 and provide its write token through
   `GITHUB_TOKEN` in the local environment. Run
   `uv run wikitrends ingest seed --project en.wikipedia`. Verify candidate categories,
   title claims, counts and snapshot location.
4. Manually dispatch **backfill** on main with source `per_article`, project
   `en.wikipedia`, empty topics and an inclusive 1,096-day window ending yesterday UTC.
   Start 1,095 days before the end. Repeat the same inputs if budget exhaustion leaves
   remaining work. Check the run summary and latest valid snapshot.
5. Keep deployment off. Manually dispatch **ingest-daily** and inspect its cutoff, counts,
   freshness and publication. The job runs `wikitrends run --project en.wikipedia --out ../web/public`
   from `pipeline/`. Failed ingestion, no newly complete date and gate failure block publication.
   Investigate shrink before considering a manual `--allow-shrink` override.

## 4. Launch and recovery

1. After owner review, set `WIKITRENDS_DEPLOY=1` for the next available daily date.
   Dispatch on main. Check the Pages URL, metadata, CSP, sitemap, topic navigation,
   comparison chart, mobile layout, freshness and GitHub email settings.
2. A snapshot commits before the Pages upload. On an upload failure the previous
   deployment stays in service. For same-day recovery restore the last validated
   snapshot into an empty lake, validate, export, rebuild with the approved site URL
   and use the approved upload procedure. Repeating daily ingestion with no new
   date intentionally fails. For bad data see [snapshot rollback](docs/runbooks/snapshots.md)
   and restore the previous Pages deployment. Disable deployment during investigation.
3. Only after separate scheduling approval, choose a UTC slot within D-S1 and uncomment
   the reviewed schedule. The example lists several retry slots. Avoid redundant runs
   after success because a no-work run fails closed. Verify the first scheduled run.
