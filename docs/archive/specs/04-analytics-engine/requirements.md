# Spec 04 — Analytics Calculation Engine: Requirements

## Introduction

Compute every statistic the site shows — growth, totals, peaks, rankings, records, breakouts and
automated-traffic flags — from `fct_topic_daily` and `fct_wiki_leaderboard`, with formulas that are
documented in `METHODOLOGY.md` and verified by tests.

Dependencies: Spec 03. Blocks: Spec 05.

All thresholds below are defaults in `config/pipeline.yaml`, mirrored to dbt vars.

## Requirement 1 — Windowed statistics

**User story:** As a visitor, I want stable, comparable growth numbers, so that tiny or noisy
baselines do not produce absurd percentages.

1. `ma7`, `ma28` SHALL be the mean of observed views in the trailing window ending at the row date,
   and SHALL be NULL when fewer than 5 of 7 / 21 of 28 days are observed.
2. `pct_1d` SHALL be `v[t] / v[t-1] − 1`, NULL unless both days are observed and `v[t-1] ≥ min_base_daily` (100).
3. `pct_7d` SHALL be `sum(t−6..t) / sum(t−13..t−7) − 1`, NULL unless each window has ≥ 6 observed
   days and the prior sum ≥ 7 × `min_base_daily`.
4. `pct_30d` SHALL be defined the same way with 30-day windows, ≥ 27 observed days each.
5. WHEN a percentage is NULL because of a small baseline THE row SHALL carry `growth_flag = 'low_base'`
   so the UI can show "new"/"—" instead of a number.

## Requirement 2 — Topic summary statistics

1. `agg_topic_stats` SHALL provide per (topic, project): latest date and views, totals for 7/30/365
   days with observed-day counts, average daily views over observed days, first observed date,
   peak views and peak date (earliest date on ties), days observed, days missing.
2. Totals over windows with missing days SHALL be marked `incomplete = true`.

## Requirement 3 — Rankings

1. THE system SHALL rank tracked topics by latest-day views (overall and per primary category), using
   `rank()` semantics with deterministic tie-break by topic_id.
2. THE system SHALL produce Wikipedia-wide leaderboards per date from `fct_wiki_leaderboard`
   excluding non-article pages and automation-flagged rows, re-ranked after exclusion, and SHALL keep
   the original source rank.
3. Every ranking output SHALL include `universe` (`tracked` | `wiki`), `universe_size`, `as_of_date`
   and `coverage` (share of expected inputs present).
4. THE system SHALL produce homepage lists: most viewed, trending (largest absolute 7-day increase),
   fastest growing (highest `pct_7d`), biggest declines (lowest `pct_7d`), each excluding `low_base` rows.

## Requirement 4 — Breakout detection

**User story:** As a visitor, I want to see topics with unusual surges, so that I discover what is
emerging, without being shown statistical noise.

1. For each topic-day THE system SHALL compute a baseline over the 28 days ending the day before:
   median `m`, median absolute deviation `d`, observed-day count `n`.
2. Effective scale SHALL be `s = max(1.4826 × d, 0.05 × m, 10)`; robust score `z = (v − m) / s`.
3. A day SHALL be a breakout IF `n ≥ 21` AND `v ≥ 2,000` AND `v ≥ 3 × m` AND `z ≥ 6`.
4. A topic with `n < 21` SHALL be eligible only as `new_entrant` IF `v ≥ 10,000`.
5. `sustained_days` SHALL count consecutive days up to t with `z ≥ 3`.
6. `fct_breakouts` SHALL store `m, d, s, n, v, z`, the gate results and the variant used, so the UI
   can explain each breakout.
7. THE system SHALL support a weekday-adjusted baseline variant (median of the same weekday over the
   previous 8 weeks) selectable by config; the default SHALL be chosen by the backtest (Req. 6).

## Requirement 5 — Automated-traffic flags

1. A wiki leaderboard row SHALL be flagged `automation_suspect` IF views ≥ 10,000 AND
   (desktop share ≥ 0.95 OR desktop share ≤ 0.05), using dump access-method components; for dates
   with only top-API data (no access split), the flag SHALL be `unknown` rather than false.
2. Titles in `config/exclusions.yaml` SHALL be flagged `manual_exclusion` with a reason.
3. Flags SHALL never delete data; they control default visibility and are shown on demand.

## Requirement 6 — Methodology validation

1. THE repository SHALL include a backtest that uses Wikidata dates (P577 publication, P570 death)
   of tracked topics as labelled events and reports recall within ±3 days and the number of
   breakouts per day, for each baseline variant.
2. THE backtest report SHALL be committed to `docs/benchmarks/breakout-backtest.md`.
3. `METHODOLOGY.md` SHALL document every formula, threshold and limitation in this spec.

## Requirement 7 — Historical records

1. THE system SHALL compute per category: highest single-day views (topic, date), most days at #1,
   and per topic: all-time peak and best rank achieved in category.

## Testing requirements

- A pure-Python reference implementation (`wikitrends.metrics.reference`) used only in tests;
  Hypothesis-generated series are evaluated by both SQL and reference and must match.
- Properties: scaling all views by k leaves percentages and z unchanged (except where floors bind);
  missing days never produce non-NULL percentages in insufficient windows; breakouts never fire
  when `v < 2,000`.
- Hand-computed golden cases for each formula.

## Completion criteria

- All metrics produced on real data in the daily run.
- Backtest report committed; default variant chosen and recorded in METHODOLOGY.md.
- Owner reviews the top 20 breakouts for 5 sample days and agrees they are plausible.
