# Design

Astro reads the validated public index at build time. React islands request only local files and share per-slug promises. A missing index yields no detail paths. The query fallback validates the slug before fetching.

Use UTC dates through each topic's cutoff. Select aggregate points by period start and retain their published completeness. Durations are 7, 30, 90, 365 and 1,096 days inclusive. Summaries ignore nulls. Align by sorted date union and preserve nulls when the peak is zero in normalized mode.

Load a modular ECharts canvas renderer on demand. Keep raw counts for tooltip and table use. Dispose charts and resize observers on cleanup. Encode ordered slugs, range, grain and mode in browser history. Defaults are 90 days, daily, absolute.
