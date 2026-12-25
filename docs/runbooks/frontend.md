# Offline frontend preview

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
