# Phase 6A — Offline implementation and verification

- [x] Add complete restore, unified daily orchestration and failure tests.
- [x] Build public pages, metadata, sitemap, headers and contract tests.
- [x] Run synthetic browser and accessibility checks, remove fixtures and verify a clean build.
- [x] Validate manual workflows and update launch documentation.

# Phase 6B — Owner decisions, live backfill and launch

- [x] D-S1. Public repository `LeonDes7/WikiTrends`. Run once daily at 07:00 UTC
  (`0 7 * * *`) only after the first verified deployment. Keep spending disabled.
- [x] D-S2. Use `https://github.com/LeonDes7/WikiTrends` as the public Wikimedia User-Agent contact.
- [x] D-S3. Store snapshots in `LeonDes7/WikiTrends` with the built-in Actions `GITHUB_TOKEN`.
  Leave snapshot overrides unset. No PAT is needed.
- [x] The owner verified and approved all 14 Wikidata class mappings, including `anime_and_manga`.
  Allow 70 automatic topics per category (980 total) plus up to 20 manual topics.
- [ ] Configure free services and credentials.
- [ ] Run the live smoke test.
- [ ] Seed topics and verify the manual additions.
- [ ] Backfill the 1,096-day history.
- [ ] Validate a manual daily run.
- [ ] Review the production build, approve the first deployment and verify the live site.
- [ ] Enable the single daily schedule after deployment verification and check its first run.
