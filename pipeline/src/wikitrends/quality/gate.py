"""Read-only checks shared by transform, validate and export."""

from datetime import date
from pathlib import Path

import duckdb
import yaml

from wikitrends.config import Settings
from wikitrends.errors import DataQualityError
from wikitrends.runctx import utcnow
from wikitrends.sources.contracts import FIRST_DAY

TABLES = {
    "silver/pageviews_daily": ("title", "date"),
    "gold/dim_topic": ("qid",),
    "gold/fct_topic_daily": ("qid", "date"),
    "gold/agg_topic_period": ("qid", "grain", "start"),
    "gold/agg_topic_stats": ("qid",),
    "state/slugs": ("qid",),
}
MAX_AGE = 3
MIN_RETAINED = 0.9


def attach(db: duckdb.DuckDBPyConnection, root: Path) -> None:
    for path in TABLES:
        db.read_parquet(str(root / (path + ".parquet")), hive_partitioning=False).create_view(
            path.split("/")[1]
        )


def integrity(db: duckdb.DuckDBPyConnection, categories: list[str], today: date) -> date:
    for path, keys in TABLES.items():
        name = path.split("/")[1]
        nulls = " or ".join(f"{k} is null" for k in keys)
        grain = ", ".join(keys)
        if db.execute(
            f"select {grain} from {name} group by all having count(*)>1 or {nulls} limit 1"  # noqa: S608
        ).fetchone():
            raise DataQualityError(f"invalid grain in {path}")
    checks = {
        "silver": (
            """select 1 from pageviews_daily where views is null or views < 0
            or requested_at is null or run_id is null or date < ? or date > ? or date >= ?""",
            [FIRST_DAY, today, utcnow().date()],
        ),
        "topic": (
            """select 1 from dim_topic d left join slugs s using(qid)
            where d.category is null or d.category not in (select unnest(?))
            or d.slug is null or d.title is null or d.title='' or d.slug is distinct from s.slug
            or not regexp_full_match(d.qid,'Q[0-9]+') or former_titles is null""",
            [categories],
        ),
        "slug": (
            """select slug from slugs group by slug having count(*)>1
            or slug is null or not regexp_full_match(slug,'[a-z0-9-]+')""",
            [],
        ),
        "title claims": (
            """with claims as (select qid,unnest(list_prepend(title,former_titles)) t
            from dim_topic) select t from claims group by t having count(distinct qid)>1
            or t is null or t=''""",
            [],
        ),
        "first date": (
            """select d.qid from dim_topic d left join pageviews_daily p using(title)
            group by d.qid,d.first_date having d.first_date is distinct from min(p.date)""",
            [],
        ),
        "stats": (
            """select 1 from dim_topic d full join agg_topic_stats s using(qid)
            where s.qid is null or d.qid is null or latest_views < 0 or peak_views < 0
            or curr_7d < 0 or prev_7d < 0 or curr_30d < 0 or prev_30d < 0 or yoy_30d < 0
            or avg_daily < 0 or peak_date < first_date
            or peak_date > (select max(date) from fct_topic_daily)""",
            [],
        ),
        "daily": (
            """select 1 from fct_topic_daily f left join dim_topic d using(qid)
            left join pageviews_daily p on p.title=d.title and p.date=f.date
            where first_date is null or f.date < first_date or f.views < 0
            or (f.views is null) != (p.views is null)
            or f.date > (select max(date) from pageviews_daily)""",
            [],
        ),
        "period": (
            """select 1 from agg_topic_period left join dim_topic using(qid)
            where views < 0 or grain not in ('week','month') or first_date is null
            or start < date_trunc(grain,first_date) or start != date_trunc(grain,start)
            or start > (select max(date) from fct_topic_daily)""",
            [],
        ),
    }
    for label, (query, args) in checks.items():
        if db.execute(query, args).fetchone():
            raise DataQualityError(f"invalid {label}")
    row = db.execute("""with coverage as (
        select p.date,count(*) as observed from pageviews_daily p
        join dim_topic d using(title) group by p.date
    ) select max(date) from coverage c where observed >= 0.95 *
        (select count(*) from dim_topic where first_date<=c.date)""").fetchone()
    if not row or not isinstance(row[0], date) or (today - row[0]).days > MAX_AGE:
        raise DataQualityError("no fresh complete date")
    as_of: date = row[0]
    if db.execute(
        """select d.qid from dim_topic d left join fct_topic_daily using(qid)
        group by d.qid,first_date having count(date)!=greatest(0,? - first_date + 1)
        or max(date)>?""",
        [as_of, as_of],
    ).fetchone():
        raise DataQualityError("incomplete daily spine")
    return as_of


def gate(
    settings: Settings,
    root: Path,
    *,
    reference_date: date | None = None,
    allow_shrink: bool = False,
) -> tuple[date, dict[str, int]]:
    try:
        cfg = settings.resolve_path(Path("config/categories.yaml"))
        categories = list(yaml.safe_load(cfg.read_text(encoding="utf8"))["categories"])
        with duckdb.connect() as db:
            attach(db, root)
            day = integrity(db, categories, reference_date or utcnow().date())
            counts = {
                "tracked_topics": len(db.table("dim_topic")),
                "silver_rows": len(db.table("pageviews_daily")),
            }
            runs = settings.lake_root / "ops/runs"
            if not allow_shrink and any(runs.glob("*.parquet")):
                prior = db.execute(
                    """select counters from read_parquet(?,union_by_name=true)
                    where command='transform' and status='success'
                    order by finished_at desc,run_id desc limit 1""",
                    [str(runs / "*.parquet")],
                ).fetchone()
                for key, value in counts.items():
                    if prior and value < prior[0].get(key, 0) * MIN_RETAINED:
                        raise DataQualityError(f"{key} shrank by more than 10%")
            return day, counts
    except (duckdb.Error, OSError, yaml.YAMLError, KeyError, TypeError) as exc:
        raise DataQualityError(str(exc)) from exc
