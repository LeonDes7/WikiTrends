# Product Guidelines

## What WikiTrends is

A free, open-source analytics site for Wikipedia pageviews: rankings, trends, breakouts, comparisons
and historical exploration. Inspired by SteamDB (records, rankings, detail pages), Google Trends
(comparisons), TradingView (charts) and WikiShark (Wikipedia traffic).

Two equal goals: a site people return to and share, and a portfolio-grade data platform.

## Audience

- Curious visitors: "what is trending", "X vs Y", "what was popular on my birthday".
- Journalists, researchers, fans and analysts who need correct numbers with clear caveats.
- Developers who want the open data (static JSON API, Parquet snapshots).
- Technical recruiters reading the repository.

## Product principles

1. **Useful data on first paint.** The homepage opens on tables and charts, not a hero section.
2. **Density over decoration.** Compact sortable tables, small type scale, minimal padding, no
   decorative gradients, no gratuitous animation, few rounded cards.
3. **Every number is real and traceable.** No placeholders or sample data in production. Every
   number comes from a pipeline run with a run id.
4. **Honest framing.** Rankings state their universe ("among 1,000 tracked topics" vs "all English
   Wikipedia articles") and coverage. Gaps are shown as gaps.
5. **No accounts, no tracking.** Personal features use browser storage only.
6. **Shareable by default.** Every view state is in the URL.

## Visual direction

- Dark mode default (navy/charcoal backgrounds), optional light mode later.
- Blue/cyan accents; green = increase, red = decrease, always paired with a sign or arrow so color
  is never the only signal.
- WCAG 2.2 AA contrast, full keyboard navigation, visible focus states.
- Responsive: dense tables on desktop, prioritized columns on mobile.

## Navigation

The weekly dashboard links to the archive, article lookup and methodology.
Comparison shares the article route. Legacy leaderboard and comparison URLs
redirect to weekly rankings when the V2 build flag is enabled.

## Required caveats (shown on the methodology page and inline where relevant)

- Pageviews measure attention, not unique visitors, sales, players, or customers.
- Language editions are not countries.
- Missing observations are not zeros.
- Article creation, redirects and renames affect series.
- Historical rankings disclose dataset coverage.
- Statistical anomalies do not establish causation.
- Not affiliated with the Wikimedia Foundation.
