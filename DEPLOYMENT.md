# WikiTrends deployment

For production V2, follow the [automatic publication runbook](docs/runbooks/automatic-publication.md).
Scheduled ingestion hands changed snapshots to the protected Pages workflow.
Manual deployment remains available for recovery and frontend releases.

## Historical V1 Phase 6B launch checklist

V1 `ingest-daily` and `backfill` are disabled in Actions. The historical
daily workflow retains its 07:00 UTC cron expression. The steps below apply only to V1.
Live ingestion and deployment have separate approval gates. The target is a free
`*.pages.dev` site with no custom domain or paid services.

## 1. Owner approvals

- [x] D-S1. Public repository `LeonDes7/WikiTrends`. Run once daily at 07:00 UTC
  (`0 7 * * *`). Keep spending disabled.
- [x] D-S2. Use `https://github.com/LeonDes7/WikiTrends` as the public Wikimedia User-Agent contact.
- [x] D-S3. Store snapshots in `LeonDes7/WikiTrends` with the built-in Actions `GITHUB_TOKEN`.
  Leave snapshot overrides unset. No PAT is needed.
- [x] The owner verified and approved all 14 Wikidata class mappings, including `anime_and_manga`.
  Allow 70 automatic topics per category (980 total) plus up to 20 manual topics.

## 2. Provision and configure

After approval create a free Cloudflare Pages direct-upload project with production branch
`main`. Confirm the assigned HTTPS origin, account and project. Avoid a second automatic
Git integration. Configure these in Actions settings.

| Name | Kind | Use |
|---|---|---|
| WIKITRENDS_CONTACT | Variable | Approved public contact mapped to WIKITRENDS_USER_AGENT__CONTACT |
| WIKITRENDS_LIVE | Variable | Set to 1 for approved scheduled and manual runs on main |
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

- [ ] Use a fresh isolated checkout with an empty working lake. From `pipeline/` install
   locked dependencies. Set local environment variables `WIKITRENDS_LIVE=1` and
   `WIKITRENDS_USER_AGENT__CONTACT` to D-S2. Run `uv run wikitrends config validate --require-contact`.
- [ ] After live smoke approval run `uv run pytest -m live tests/live/test_endpoints.py`.
   This includes a dump HEAD probe. Stop on policy warnings, unexpected responses or charges.
   No dump download or reconciliation study is needed.
- [ ] In an approved Actions job with `contents: write`, set `WIKITRENDS_SNAPSHOTS__BACKEND=github_release`, explicitly set
   `WIKITRENDS_SNAPSHOTS__GITHUB_REPO` to D-S3 and map `${{ github.token }}` to
   `GITHUB_TOKEN` for the seed step. The built-in token is unavailable locally. Run
   `uv run wikitrends ingest seed --project en.wikipedia`. Verify candidate categories,
   title claims, counts and snapshot location. Seeding checks the manual AI QIDs against
   English Wikipedia sitelinks and stops if a title is missing or differs. Correct any
   mismatches before retrying.
- [ ] Manually dispatch **backfill** on main with source `per_article`, project
   `en.wikipedia`, empty topics and an inclusive 1,096-day window ending yesterday UTC.
   Start 1,095 days before the end. Repeat the same inputs if budget exhaustion leaves
   remaining work. Check the run summary and latest valid snapshot.
- [ ] Keep deployment off. Manually dispatch **ingest-daily** and inspect its cutoff, counts,
   freshness and publication. The job runs `wikitrends run --project en.wikipedia --out ../web/public`
   from `pipeline/`. Failed ingestion, no newly complete date and gate failure block publication.
   Investigate shrink before considering a manual `--allow-shrink` override.

## 4. Launch and recovery

- [ ] After owner review, set `WIKITRENDS_DEPLOY=1` for the next available daily date.
   Dispatch on main. Check the Pages URL, metadata, CSP, sitemap, topic navigation,
   comparison chart, mobile layout, freshness and GitHub email settings.

A snapshot commits before the Pages upload. On an upload failure the previous
deployment stays in service. For same-day recovery restore the last validated
snapshot into an empty lake, validate, export, rebuild with the approved site URL
and use the approved upload procedure. Repeating daily ingestion with no new
date intentionally fails. For bad data see [snapshot rollback](docs/runbooks/snapshots.md)
and restore the previous Pages deployment. Disable deployment during investigation.

- [ ] Verify the scheduled `ingest-daily` run in GitHub Actions and review its job summary.
