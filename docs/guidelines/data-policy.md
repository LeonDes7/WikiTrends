# Data Policy

These rules are non-negotiable for humans and AI assistants working on this repository.

## Sources

- Allowed: Wikimedia Analytics API (pageviews), Wikimedia dumps, MediaWiki Action API, Wikidata.
  All facts about them are in `DATA_SOURCES.md`; update that file when behavior changes.
- Not allowed: scraping third-party analytics sites, paid APIs, LLM services.
- New sources need a license check and an entry in `DATA_SOURCES.md` before code uses them.

## Licensing

- Pageview data and Wikidata are CC0. Credit Wikimedia anyway.
- Wikipedia article text is CC BY-SA 4.0: do not copy it into the product. Use Wikidata labels and
  descriptions (CC0) and link to the article.
- No Commons images unless the per-file license is recorded and attributed.
- No Wikimedia logos. State "not affiliated with the Wikimedia Foundation".

## Wikimedia API etiquette

- Every request sends `User-Agent: WikiTrends/<version> (<contact>) <library>/<version>`.
- Concurrency 1 per host. Default budget 60 requests/minute (configurable, hard ceiling 150).
- Honor `Retry-After` on 429/503; without it wait ≥ 5 s with exponential backoff and jitter.
  A 429 slows the whole session, not just the failing request.
- Cache responses; never request the same immutable key twice (past dates are immutable).
- Prefer bulk dumps for anything that scales with the number of articles.
- Visitors to the website never trigger requests to Wikimedia from our infrastructure.

## Correctness

- Never fabricate, interpolate into, or "fill" production statistics.
- Missing ≠ zero. Store observed values only; mark status explicitly
  (`observed`, `zero_implied`, `missing`, `before_creation`).
- Test fixtures live under `tests/` and `fixtures/` only, are labelled synthetic, and can never
  reach a production build.
- A failed data-quality gate blocks publication; the site keeps the last good data.
- Every published dataset carries the run id, git sha and latest complete date.

## Privacy

- No accounts, no cookies for tracking, no third-party trackers.
- Watchlists and preferences live in the visitor's browser (IndexedDB/localStorage).
- If analytics is ever added it must be cookieless and aggregate (e.g. Cloudflare Web Analytics),
  documented in the privacy section of the About page.

## Secrets

- Never commit credentials. Secrets live in GitHub Actions secrets or local `.env` (git-ignored).
- Tokens get least privilege (e.g. R2 token scoped to one bucket, Pages token scoped to one project).
- Logs must not print secrets or full request headers containing tokens.
