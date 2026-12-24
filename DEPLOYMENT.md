# Deployment

Status: nothing is deployed. Publishing the website and pushing to a remote repository both
require the owner's explicit approval. Spec 12 completes this document.

## Target environment ($0/month)

| Component | Service | Plan | Verified limits (2026-12-24) |
|---|---|---|---|
| Source, CI, scheduling | GitHub, public repository `wikitrends` | Free | Standard runners free for public repos; 6 h per job; scheduled workflows disabled after 60 days without repository activity |
| Lake snapshots | GitHub Releases | Free | ≤ 1,000 assets per release, each < 2 GiB, no total size or bandwidth limit |
| Website | Cloudflare Pages, `*.pages.dev` | Free | 20,000 files, 25 MiB per file, 500 builds/month, static requests free and unlimited |

No custom domain, no R2, no paid plan (owner decision 2026-12-24).

## Secrets and variables

| Name | Where | Used by | Scope |
|---|---|---|---|
| `GITHUB_TOKEN` | Provided by Actions | Snapshot publish/restore | `contents: write` only in the publishing job |
| `WIKITRENDS_USER_AGENT__CONTACT` | Repository variable | Wikimedia requests (Spec 02) | Public value: the repository URL |
| `CLOUDFLARE_API_TOKEN` | Repository secret (later) | `wrangler pages deploy` (Spec 12) | Pages:Edit on one project |
| `CLOUDFLARE_ACCOUNT_ID` | Repository variable (later) | Same | — |

## Snapshot backend in CI

```yaml
env:
  WIKITRENDS_SNAPSHOTS__BACKEND: github_release
  WIKITRENDS_SNAPSHOTS__GITHUB_REPO: ${{ github.repository }}
  GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}
```

See [docs/storage-lifecycle.md](docs/storage-lifecycle.md) and
[docs/runbooks/snapshots.md](docs/runbooks/snapshots.md).

## Planned (Spec 12)

Daily workflow with catch-up and several cron slots, failure notifications (failed-run e-mail
plus an automatically opened issue), freshness monitor, keepalive against the 60-day schedule
disable, atomic site deploys (build → validate → deploy; Pages keeps previous deployments for
rollback), weekly `snapshot prune --apply`.
