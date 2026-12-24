# Security Policy

## Reporting a vulnerability

Please report security issues privately through GitHub's **"Report a vulnerability"** button
(Security → Advisories) on the repository, not in public issues. Expect an acknowledgement within
7 days. This is a volunteer project with no bug bounty.

## Scope

In scope: the pipeline code, GitHub Actions workflows, the published static site and its data.
Out of scope: Wikimedia services, GitHub, Cloudflare.

## Practices

| Area | Practice |
|---|---|
| Secrets | Only in GitHub Actions secrets or a local git-ignored `.env`. Never in config files (the loader rejects `github_token` in YAML) |
| Logs | JSON logs redact secret-like keys and any registered secret value |
| CI permissions | Workflows default to `contents: read`; write access only for jobs that publish |
| Supply chain | Actions pinned to commit SHAs; lockfiles committed (`uv.lock`, `pnpm-lock.yaml`); Dependabot monthly |
| Secret scanning | gitleaks in pre-commit and in CI on full history |
| Untrusted data | Snapshot manifests are validated before restore (no absolute paths, no `..`, restricted characters); every restored file is SHA-256 verified |
| Downloads | GitHub asset downloads follow redirects without the Authorization header |
| Privacy | No accounts, no tracking cookies, no personal data collected. Watchlists stay in the visitor's browser |
| Site | Static files only; no server-side code runs on Cloudflare in the current architecture |
