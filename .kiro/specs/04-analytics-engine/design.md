# Spec 04 — Analytics Calculation Engine: Design

## Where computation happens

All production metrics are dbt models over `fct_topic_daily` (DuckDB window functions):

| Model                        | Grain                                       | Contents                                                        |
| ---------------------------- | ------------------------------------------- | --------------------------------------------------------------- |
| `int_topic_daily_windows`    | topic × project × date                      | ma7, ma28, window sums and observed counts                      |
| `fct_topic_metrics_daily`    | topic × project × date                      | pct_1d/7d/30d, growth_flag, baseline m/d/s/n, z, sustained_days |
| `fct_breakouts`              | topic × project × date (breakout days only) | components, gates, variant                                      |
| `agg_topic_stats`            | topic × project                             | Req. 2                                                          |
| `agg_rankings_latest`        | universe × category × rank                  | Req. 3.1, 3.3                                                   |
| `agg_home_lists`             | list × rank                                 | Req. 3.4                                                        |
| `fct_wiki_leaderboard_clean` | project × date × clean_rank                 | Req. 3.2, Req. 5                                                |
| `agg_records`                | category / topic                            | Req. 7                                                          |

Rolling median and MAD in DuckDB: `median(views) over (partition by topic_id order by date rows
between 28 preceding and 1 preceding)` gives `m`. MAD is `median(abs(v − m))` with a different `m`
per row, which one window function cannot express. Two candidate implementations:

1. **List window (preferred):** `list(views) over (… rows between 28 preceding and 1 preceding)`,
   then a SQL macro computes median and MAD from the list with `list_transform` and
   `list_aggregate`.
2. **Self-join:** join each date to its 28 preceding days. At 5,000 topics this creates
   ~27 M × 28 ≈ 760 M intermediate rows [Estimate], so it is the fallback only.

Task 2.2 benchmarks both on the real lake and records the result.

## Why these definitions

- **Window sums for 7d/30d growth** instead of point-to-point: one noisy day cannot swing the
  weekly figure; weekday effects cancel in 7-day windows.
- **Median/MAD** instead of mean/std: a single past spike does not inflate the baseline.
- **Three floors on `s`** (MAD, 5 % of median, 10 views): stops near-constant low-traffic pages from
  producing enormous z-scores.
- **Absolute floor (2,000 views) and ratio floor (3×)**: a breakout must matter in absolute terms
  and in relative terms.
- **Excluding day t from the baseline**: the spike cannot dampen its own score.

These defaults are starting points from common robust-statistics practice, not tuned values; the
backtest (Req. 6) is how they get tuned, and METHODOLOGY.md records the final choice.

## Backtest

```
events = tracked topics with P577 or P570 in [2016-01-01, latest]
for variant in (trailing28, weekday8w):
    recall    = share of events with a breakout in [event−3d, event+3d]
    volume    = breakouts per day (median, p95)
    precision proxy = share of breakouts within ±3d of any Wikidata date for that topic
```

The precision proxy undercounts real-world events with no Wikidata date (that is fine for comparing
variants, not as an absolute score; the report says so).

## Testing

- `pipeline/tests/metrics/test_reference.py`: golden cases.
- `pipeline/tests/metrics/test_sql_vs_reference.py`: Hypothesis generates series with gaps,
  spikes and flat segments; loads them into DuckDB; runs the compiled dbt SQL; compares with the
  reference within 1e-9.
- dbt unit tests for gate logic and flags.
