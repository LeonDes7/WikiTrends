# Spec 04 — Analytics Calculation Engine: Tasks

- [ ] 1. Reference implementation and golden cases
  - [ ] 1.1 `wikitrends.metrics.reference` (tests-only use) for MA, growth, median/MAD, z, gates
  - [ ] 1.2 Hand-computed golden cases
  - _Requirements: Testing requirements_

- [ ] 2. Window metrics
  - [ ] 2.1 `int_topic_daily_windows` (MA, sums, observed counts)
  - [ ] 2.2 Benchmark list-aggregation vs self-join for rolling MAD; choose and record
  - [ ] 2.3 `fct_topic_metrics_daily` with growth flags
  - [ ] 2.4 SQL-vs-reference Hypothesis tests
  - _Requirements: 1.1–1.5, 4.1, 4.2, 4.5_

- [ ] 3. Summary statistics and records
  - [ ] 3.1 `agg_topic_stats`
  - [ ] 3.2 `agg_records`
  - _Requirements: 2.1, 2.2, 7.1_

- [ ] 4. Rankings and homepage lists
  - [ ] 4.1 `agg_rankings_latest` with universe metadata
  - [ ] 4.2 `agg_home_lists`
  - _Requirements: 3.1, 3.3, 3.4_

- [ ] 5. Automated-traffic flags and clean leaderboards
  - [ ] 5.1 Desktop-share flag from dump components; `unknown` for API-only dates
  - [ ] 5.2 `config/exclusions.yaml` (initial list from Phase 0 observations) and manual flag
  - [ ] 5.3 `fct_wiki_leaderboard_clean`
  - _Requirements: 3.2, 5.1–5.3_

- [ ] 6. Breakouts
  - [ ] 6.1 `fct_breakouts` with both baseline variants
  - [ ] 6.2 Backtest script and report in `docs/benchmarks/breakout-backtest.md`
  - [ ] 6.3 Choose default variant; owner review of sample days
  - _Requirements: 4.3–4.7, 6.1, 6.2_

- [ ] 7. Methodology
  - [ ] 7.1 Write `METHODOLOGY.md` sections for every formula, threshold, flag and limitation
  - _Requirements: 6.3_
