# Frontend preview

## V2 weekly dashboard

Build from an isolated checkout with dependencies installed. From `web/` in PowerShell,
use the following for a local synthetic preview only.

```powershell
$env:WIKITRENDS_V2_UI = "1"
$env:WIKITRENDS_V2_SNAPSHOT = node e2e/fixtures/weekly.ts
corepack pnpm build
corepack pnpm test:e2e e2e/weekly.spec.ts e2e/articleAnalytics.spec.ts e2e/lookup.spec.ts
corepack pnpm preview --host 127.0.0.1 --port 4391
```

Open `http://127.0.0.1:4391/weekly/`. Browser tests mock Wikimedia and apply the
built CSP. In an ordinary preview, submitting a search or opening a selected article
contacts Wikimedia. Never publish the synthetic preview.

- The archive groups weeks by year. Previous and Next skip withheld dates.
  Each published Monday has a permanent URL under `/weekly/YYYY-MM-DD/`.
  Latest week returns to `/weekly/`.
- The cards describe the entire selected leaderboard. Biggest riser uses the
  largest positive rank gain, breaking ties in published order. Unknown history
  gives a lower bound or an unavailable new-entry count. Returning is distinct from new.
- Filtering and sorting operate locally before slicing into 100-row pages.
  Rank always shows the published position. Movement sorts by signed rank change,
  with missing changes last. Data details shows coverage dates. Publication IDs remain in the weekly JSON.
- Use the header search to open Wikipedia suggestions. On the article page, submit
  a search and press Down to focus the results. Use Up, Down and Enter to select.
  Compare opens `/article/?compare=1`. Choose a color slot or a suggested pair. From a chart, + Compare keeps the current title. Replace or remove selections, retry a failed
  title, or share the address bar URL with titles, range and scale. Normalization uses
  each article's own peak. Gaps remain missing.
- The legacy dashboard, rankings, categories, topics and comparison paths have
  Pages redirects to weekly rankings. The local static fallback also forwards
  both methodology URLs to `/about/#methodology`.

For an authorized Pages preview, use a separate clean checkout and a verified
restore of a real `v2lake-` release. Set `WIKITRENDS_V2_SNAPSHOT` to that release
directory and `WIKITRENDS_SITE_URL` to the preview origin before building.
Check `dist/_headers`, `dist/_redirects`, sitemap and all weekly paths. The existing
workflow permits main or v2 in YAML. The protected environment restricts
deployment to main. For a branch preview, verify the Pages project is
`wikitrends` and its production branch is `main` before using a dedicated,
non-production branch name with Wrangler. Verify actual HTTP 302 responses and
the CSP on the resulting preview origin. Do not change the production branch.

## General-audience publication policy

The release stays immutable. With a restored V2 snapshot configured as above, run
`node scripts/audience-audit.ts` from `web/` before publishing. Check
`.cache/audience-<release>/report.md` and `changes.json` at the repository root.
These are internal review files. Never put them in `public/` or `dist/`.

The public build filters the entire archive before it renders pages or writes weekly
JSON. For each affected week it uses the same ordering as the Python ranker to
fill vacancies from the restored silver observations. If those are unavailable,
only the remaining published rows are shown. It derives rank change, streak and
new-entry state chronologically from the eligible archive. The raw warehouse,
release data, revision IDs and publication timestamps remain unchanged.

Maintain `web/src/lib/audienceRules.ts` using reviewed whole titles, aliases and
page IDs. Check namesakes, mixed-use platforms and mainstream works before adding
a rule. Explicit allow entries take precedence. Verify evidence before adding a
title and its direct Wikipedia categories to `cachedCategories`. Never infer
membership from parent categories or substrings. New articles are tested against
these rules at each build. The archive has no general category feed, so an unknown
subject can remain until reviewed. Browser search checks known names and IDs.
Article resolution requests only the listed direct categories in its normal API
query and remembers blocked redirects for that browser session. Lookup results
are not written to the archive. This is a curated policy with incomplete coverage.

## V1 rollback preview

Unset `WIKITRENDS_V2_UI` and `WIKITRENDS_V2_SNAPSHOT` for the following steps.

With the project dependencies already installed, run `corepack pnpm dev` from `web/`.
Without a dataset, the dashboard shows the unpublished state when the JSON URLs return 404.
The category directory and its 14 routes are generated independently of data.

For a populated preview, point `WIKITRENDS_LAKE__ROOT` at an isolated synthetic lake
that has passed `wikitrends transform`. From the repository root, run
`uv --offline --project pipeline run wikitrends export --out web/public`.
The export replaces the local `web/public/data/v1/` subtree. Use a dedicated preview
checkout. Git and Prettier ignore this directory, but Astro copies it into builds.
Keep synthetic exports out of deployment artifacts.

Press / to focus search, use arrow keys to select and Escape to dismiss. Enter follows
the selected topic link. Generate the export before building topic routes. Check a category route with
a query such as `/categories/science/?q=earth&sort=pct_7d&dir=desc&page=1`.
Category pages lock their category. The full table shows 50 rows per page.

From `web/`, run `corepack pnpm check`, `corepack pnpm lint`, `corepack pnpm format:check`,
`corepack pnpm test` and `corepack pnpm build`. Inspect `dist/` for the home page,
rankings, the directory and one page per configured category. A clean checkout builds
22 pages including `/topics/` and `/compare/`. With a public index, expect 22 plus one
page per topic. Rebuild after changing the index. For a history file available without
a generated route, use `/topics/?slug=synthetic-1`, substituting a valid exported slug.

With the synthetic fixture, try
`/compare/?topics=synthetic-1,synthetic-2&range=90d&grain=daily&mode=normalized`.
Back and Forward restore the selection. A normalized score of 100 represents the
topic's peak within the selected range. A zero peak leaves the normalized line empty.
Weekly and monthly ranges select by period start. A short range can therefore contain
no monthly point. Tooltips flag incomplete periods, and summaries include observed
partial totals. The table stays in raw units.

After previewing, remove only the synthetic `web/public/data/` created for this preview
and run a clean build. Verify that the dashboard and ranking entry modules have no
dependency on the ECharts renderer or zrender chunks.

## Browser verification

Use a dedicated checkout with no `web/public/data/`. With locked dependencies and
Chromium already installed, run from `pipeline/`. The Windows configuration also
supports installed Chrome when Playwright's matching Chromium binary is absent.

```sh
uv run --offline python -c "import os,tempfile; from pathlib import Path; from tests.fakes.warehouse import synthetic; from wikitrends.cli import main; tmp=tempfile.TemporaryDirectory(); os.environ['WIKITRENDS_LAKE__ROOT']=tmp.name; synthetic(Path(tmp.name)); raise SystemExit(main(['transform']) or main(['validate']) or main(['export','--out','../web/public']))"
cd ../web
corepack pnpm build
corepack pnpm test:e2e
```

Expect five fixture topic pages. The suite starts Astro preview at 127.0.0.1 port 4391
and applies the built CSP to documents because preview does not process Pages headers.
It checks the intentional 404 separately. Axe scans seven routes at two sizes. Automated
checks do not cover all manual accessibility requirements. Remove only the preview data
created above, rebuild without fixtures and check that `dist/data/` is absent.
