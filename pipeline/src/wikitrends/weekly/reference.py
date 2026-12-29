"""Independent DuckDB cross-check. Only resolution metadata comes from the caller."""

from collections.abc import Mapping
from datetime import date
from pathlib import Path

import duckdb

from .models import Leader

# The empty week after the oldest retained week bounds a fully censored streak.
# Keep empty published boards in the calendar even when they have no Parquet rows.
MEAN = "round_even(avg(rank_published), 2)::DOUBLE"
QUERY = """
WITH totals AS (
 SELECT title_key AS article_id, sum(views) AS observed_views,
        count(*) AS observed_days, min(rank_published) AS best_daily_rank,
        {mean} AS avg_daily_rank
 FROM observations WHERE NOT excluded GROUP BY title_key
), ranked AS (
 SELECT *, row_number() OVER (
   ORDER BY observed_views DESC, observed_days DESC, best_daily_rank, avg_daily_rank, article_id
 ) AS rank
 FROM totals QUALIFY rank <= 1000
), current_rows AS (
 SELECT r.*, m.page_id, coalesce(m.title,r.article_id) AS canonical_title,
        count(*) OVER (PARTITION BY m.page_id) AS aliases
 FROM ranked r LEFT JOIN mapping m USING (article_id)
), calendar AS (
 SELECT n, $start::DATE - (7*n)::INTEGER AS monday, w.week_start IS NOT NULL AS published
 FROM range(1, $depth) t(n)
 LEFT JOIN weeks w ON w.week_start=$start::DATE - (7*n)::INTEGER
), matches AS (
 SELECT c.article_id, d.n, d.published,
        coalesce(min(h.rank) FILTER (WHERE c.page_id=h.page_id), min(h.rank)) AS hit
 FROM current_rows c CROSS JOIN calendar d
 LEFT JOIN history h ON d.monday=h.week_start AND
    (c.page_id=h.page_id OR
     ((c.page_id IS NULL OR h.page_id IS NULL) AND c.article_id=h.article_id))
 GROUP BY c.article_id,d.n,d.published
), stats AS (
 SELECT article_id, max(hit) FILTER (WHERE n=1) AS previous_rank,
        bool_or(published AND n=1) AS prev_available,
        count(hit) AS appearances, count(*) FILTER (WHERE published) AS retained,
        min(n) FILTER (WHERE hit IS NULL) AS streak_weeks,
        NOT first(published ORDER BY n) FILTER (WHERE hit IS NULL) AS streak_censored
 FROM matches GROUP BY article_id
)
SELECT c.* EXCLUDE(aliases), $start::DATE AS week_start,
       IF(page_id IS NULL,'unresolved','resolved') AS resolution_status,
       previous_rank, previous_rank-rank AS rank_delta,
       CASE WHEN NOT prev_available THEN 'unknown'
            WHEN previous_rank>rank THEN 'rising'
            WHEN previous_rank<rank THEN 'falling'
            WHEN previous_rank=rank THEN 'steady'
            WHEN appearances>0 THEN 'returning'
            WHEN retained>=4 THEN 'new' ELSE 'unknown' END AS movement,
       streak_weeks, streak_censored,
       list_filter([CASE WHEN page_id IS NULL THEN 'unresolved'
                         WHEN aliases>1 THEN 'shared_page' END,
                    IF(observed_days=1,'single_day',NULL),
                    IF(prev_available,NULL,'previous_week_unavailable')],
                   lambda x: x IS NOT NULL) AS flags
FROM current_rows c JOIN stats USING(article_id) ORDER BY rank
"""


def reference(
    start: date, silver: Path, earlier: Mapping[date, Path], resolved: Mapping[str, tuple[int, str]]
) -> list[Leader]:
    dates = sorted(d for d in earlier if d < start)
    depth = (start - min(dates, default=start)).days // 7 + 2
    with duckdb.connect(config={"threads": 1}) as db:
        db.read_parquet(str(silver)).create_view("observations")
        db.execute("CREATE TEMP TABLE weeks AS SELECT unnest(?::DATE[]) AS week_start", [dates])
        db.execute(
            """CREATE TEMP TABLE mapping AS SELECT unnest(?::VARCHAR[]) AS article_id,
      unnest(?::BIGINT[]) AS page_id, unnest(?::VARCHAR[]) AS title""",
            [list(resolved), [r[0] for r in resolved.values()], [r[1] for r in resolved.values()]],
        )
        if dates:
            db.read_parquet([str(earlier[d]) for d in dates]).create_view("history")
        else:
            db.execute(
                "CREATE TEMP TABLE history(week_start DATE, article_id VARCHAR, "
                "page_id BIGINT, rank INTEGER)"
            )
        result = db.execute(QUERY.format(mean=MEAN), {"start": start, "depth": depth})
        names = [c[0] for c in result.description]
        return [
            Leader.model_validate(dict(zip(names, row, strict=True))) for row in result.fetchall()
        ]
