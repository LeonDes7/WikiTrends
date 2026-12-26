# Requirements Document

## Introduction

Spec 03 turns bronze data into the JSON the website reads: v1 ingestion defaults, dbt silver and
gold models, simple metrics and rankings, a quality gate and an export. It consolidates original
Specs 03, 04 and 05.

v1 scale: 1,000 English Wikipedia topics, 3 years of daily data, 14 categories.
Out of scope: dumps as a data source, Wikipedia-wide rankings, breakout models, bot detection,
multilingual support, CSV/image export, the website (Specs 04-05), deployment (Spec 06).

## Glossary

- **Pipeline**: the `wikitrends` commands `ingest`, `backfill`, `transform`, `validate`, `export`.
- **Tracked_Topic**: one Wikidata QID in the latest seed candidates.
- **Title_Set**: a Tracked_Topic's primary title plus its configured former titles.
- **Observed_Value**: a daily view count returned by the per-article API.
- **Latest_Complete_Date**: the newest date for which at least 95 % of Tracked_Topics active by
  that date have views.
- **Quality_Gate**: the checks in Requirement 7.
- **Export**: the JSON files under `data/v1/`.

## Requirements

### Requirement 1: Version 1 ingestion defaults

**User Story:** As the maintainer, I want ingestion to default to the v1 scale, so that runs stay
small without losing existing capabilities.

#### Acceptance Criteria

1. THE Pipeline SHALL default a backfill without `--from` to the last `ingest.history_days` (1096) days.
2. WHILE `ingest.use_dumps` is false, THE Pipeline SHALL ingest tracked titles from the per-article API and SHALL send no request to dumps.wikimedia.org.
3. THE Pipeline SHALL select at most `ingest.max_topics` (1000) Tracked_Topics, keeping manual additions first and then filling per-category caps deterministically.
4. THE Pipeline SHALL classify Tracked_Topics into these 14 categories: Video Games, Anime and Manga, Movies, Television, Technology, Artificial Intelligence, Programming Languages, Companies, Music, Sports, Science, Education, Public Figures, Historical Events.
5. WHILE `ingest.discovery` is false, THE Pipeline SHALL select topics only from category mappings and `config/topics/*.yaml`.
6. WHILE `ingest.use_dumps` is false, THE Pipeline SHALL record a date as `ingested` only IF at least 95 % of tracked primary titles return an Observed_Value for that date, and SHALL otherwise record `not_available` and retry it on a later run.

### Requirement 2: Silver data

**User Story:** As an analyst, I want one clean row per title and day, so that every number has one
origin.

#### Acceptance Criteria

1. THE Pipeline SHALL build `silver/pageviews_daily` with one row per (title, date) from stored per-article bronze records.
2. WHEN several records cover the same title and date, THE Pipeline SHALL keep the value from the most recently requested record.
3. THE Pipeline SHALL exclude rejected, failed and `no_data` records from silver values.
4. THE Pipeline SHALL store Observed_Values only.

### Requirement 3: Topic identity and missing data

**User Story:** As a visitor, I want a topic's history to stay continuous and gaps to look like
gaps, so that charts are not misleading.

#### Acceptance Criteria

1. THE Pipeline SHALL identify each Tracked_Topic by its QID and assign a unique lowercase slug that stays unchanged on later runs.
2. THE Pipeline SHALL compute a topic's daily views as the sum over its Title_Set.
3. IF the primary title has no Observed_Value for a date on or after the topic's first observed date, THEN THE Pipeline SHALL set that topic-day's views to null.
4. THE Pipeline SHALL omit topic-days before the first observed date.
5. THE Pipeline SHALL treat a former title without a value as contributing nothing when the primary title has a value.
6. IF two Tracked_Topics claim the same title, THEN THE Quality_Gate SHALL fail.

### Requirement 4: Aggregation and statistics

**User Story:** As a visitor, I want daily, weekly and monthly totals and growth, so that I can
read trends at different scales.

#### Acceptance Criteria

1. THE Pipeline SHALL provide per topic daily views, ISO-week sums and calendar-month sums, each period marked incomplete IF any of its days is null, absent or in the future.
2. THE Pipeline SHALL compute 1-day change, and 7-day and 30-day change as the current window sum divided by the preceding window sum minus 1.
3. THE Pipeline SHALL compute year-over-year change as the last 30-day sum divided by the 30-day sum ending 364 days earlier, minus 1.
4. IF either window has a null or absent day, or the baseline is below 100 views per day on average, THEN THE Pipeline SHALL set that change to null.
5. THE Pipeline SHALL compute per topic the peak daily views and earliest peak date, and the average daily views, over non-null days of the retained history.

### Requirement 5: Rankings and trending

**User Story:** As a visitor, I want overall and category rankings, so that I can see what is
popular and moving.

#### Acceptance Criteria

1. THE Pipeline SHALL rank Tracked_Topics by views on the Latest_Complete_Date, overall and within each category, breaking ties by QID and leaving null views unranked.
2. THE Pipeline SHALL list trending topics by largest absolute increase of the 7-day sum, gainers by highest 7-day change and losers by lowest 7-day change, excluding null values.
3. THE Export SHALL state that the ranking universe is tracked topics, with its size, category and as-of date.

### Requirement 6: Reproducible processing

**User Story:** As the maintainer, I want the same input to give the same output, so that rebuilds
are safe.

#### Acceptance Criteria

1. THE Pipeline SHALL rebuild silver and gold fully from bronze and configuration.
2. WHEN transform and export run twice on the same input, THE Pipeline SHALL produce identical data content apart from run identifiers and timestamps.
3. THE Pipeline SHALL keep slug assignments in `state/` within the lake so that they survive restores.

### Requirement 7: Quality gate

**User Story:** As the maintainer, I want bad data blocked, so that the site never shows broken
numbers.

#### Acceptance Criteria

1. THE Quality_Gate SHALL check unique grains, non-null keys, non-negative views, dates within the ingested range, exactly one category per topic and unique slugs.
2. THE Quality_Gate SHALL fail IF the Latest_Complete_Date is more than 3 days old.
3. THE Quality_Gate SHALL fail IF the Tracked_Topic count or silver row count drops by more than 10 % compared with the previous successful run, unless `--allow-shrink` is given.
4. IF the Quality_Gate fails, THEN THE Pipeline SHALL exit with code 4, keep the previous Export and publish no new silver or gold data.

### Requirement 8: JSON export and freshness

**User Story:** As the website, I want small, validated, versioned files, so that pages load fast.

#### Acceptance Criteria

1. THE Export SHALL contain `meta/freshness.json`, `home.json`, `index.json` and one `topics/{slug}.json` per Tracked_Topic.
2. THE Pipeline SHALL validate every exported file against a versioned Pydantic contract and commit JSON Schemas to `schemas/`.
3. THE Export SHALL write null for missing values.
4. THE Pipeline SHALL replace the previous Export only after all files validate.
5. THE `meta/freshness.json` file SHALL contain the Latest_Complete_Date, generation time, run id, git sha, topic count and missing-topic count.
6. THE Export SHALL keep `index.json` at or below 1 MB and each topic file at or below 100 KB uncompressed at v1 scale.
