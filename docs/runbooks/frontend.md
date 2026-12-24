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
the selected topic link. Topic routes arrive in Spec 05. Check a category route with
a query such as `/categories/science/?q=earth&sort=pct_7d&dir=desc&page=1`.
Category pages lock their category. The full table shows 50 rows per page.

From `web/`, run `corepack pnpm check`, `corepack pnpm lint`, `corepack pnpm format:check`,
`corepack pnpm test` and `corepack pnpm build`. Inspect `dist/` for the home page,
rankings, the directory and one page per configured category.
