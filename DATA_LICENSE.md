# Data License

## Code vs data

- **Source code** in this repository: Apache License 2.0 ([LICENSE](LICENSE)).
- **Published analytics data** produced by the WikiTrends pipeline (JSON under `/data/v1/`,
  Parquet snapshots, CSV exports and chart data): dedicated to the public domain under
  [CC0 1.0 Universal](https://creativecommons.org/publicdomain/zero/1.0/), to the extent that the
  content is eligible, as described below.

## What CC0 covers

Derived statistics (daily views, rankings, growth rates, breakout scores, aggregates) computed from:

| Source | Upstream license |
|---|---|
| Wikimedia pageview API and pageview dumps | CC0 1.0 |
| Wikidata (QIDs, labels, descriptions, claims, sitelinks) | CC0 1.0 |

Because both inputs are CC0, the derived data can be CC0 too.

## What CC0 does not cover

| Content | Handling |
|---|---|
| Wikipedia article text and extracts (CC BY-SA 4.0) | Not copied into the product or the data. We link to articles instead |
| Wikimedia Commons media (per-file licenses) | Not used. If ever used, each file keeps its own license and attribution |
| Trademarks ("Wikipedia", "Wikidata", Wikimedia logos) | Not licensed by us. No logos are used |
| Third-party software in the published site | Their own licenses (see NOTICE) |

Article titles appear in the data as identifiers. They are short factual names, which are
generally not considered copyrightable, and they are needed to link to the source.

## Attribution (requested, not required)

CC0 requires no attribution. We still credit the sources, and ask users to do the same:

> Data: WikiTrends, derived from Wikimedia Foundation pageview data (CC0) and Wikidata (CC0).
