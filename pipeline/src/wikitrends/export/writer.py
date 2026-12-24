"""Write the complete v1 subtree in isolation before promotion."""

from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

import duckdb

from wikitrends.config import Settings
from wikitrends.errors import DataQualityError
from wikitrends.export import contracts as c
from wikitrends.quality.gate import attach, gate
from wikitrends.runctx import git_sha, utcnow
from wikitrends.warehouse.build import promote


def save(path: Path, model: c.Contract, limit: int | None = None) -> None:
    body = model.model_dump_json().encode()
    if limit and len(body) > limit:
        raise DataQualityError(f"size limit exceeded: {path.name}")
    type(model).model_validate_json(body)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(body)


def render(db: duckdb.DuckDBPyConnection, dest: Path, day: date, run_id: str) -> None:
    cursor = db.execute("""with series as (
        select qid,list(views order by date) as daily from fct_topic_daily group by qid
    ), periods as (
        select qid,list({start:start,views:views,complete:complete} order by start)
            filter (grain='week') as weekly,
            list({start:start,views:views,complete:complete} order by start)
            filter (grain='month') as monthly
        from agg_topic_period group by qid
    )
    select * from dim_topic join agg_topic_stats using(qid)
        left join series using(qid) left join periods using(qid) order by qid""")
    fields = [item[0] for item in cursor.description]
    rows = [dict(zip(fields, r, strict=True)) for r in cursor.fetchall()]
    meta: dict[str, Any] = {
        "schema_version": 1,
        "universe": "tracked_topics",
        "size": len(rows),
        "as_of": day,
    }
    entries = []
    for row in rows:
        stats = c.Stats.model_validate(
            {
                k: round(row[k], 6) if isinstance(row[k], float) else row[k]
                for k in c.Stats.model_fields
            }
        )
        values = row["daily"] or []
        entry = c.Entry(
            slug=row["slug"],
            category=row["category"],
            label=row["label"],
            stats=stats,
            sparkline=([None] * 30 + values)[-30:],
        )
        entries.append(entry)
        topic = c.Topic(
            **meta,
            qid=row["qid"],
            title=row["title"],
            former_titles=row["former_titles"],
            wiki_url=row["wiki_url"],
            slug=entry.slug,
            label=entry.label,
            category=entry.category,
            stats=stats,
            daily=c.Daily(start=row["first_date"] if values else None, views=values),
            weekly=row["weekly"] or [],
            monthly=row["monthly"] or [],
        )
        save(dest / "topics" / (entry.slug + ".json"), topic, 100_000)

    def leaders(key: str, category: str | None = None) -> list[str]:
        ranked = sorted(
            (r[key], r["slug"])
            for r in rows
            if r[key] is not None and (category is None or category == r["category"])
        )
        return [slug for _, slug in ranked[: 20 if category is None else 5]]

    categories = sorted({e.category for e in entries})
    save(
        dest / "home.json",
        c.Home(
            **meta,
            most_viewed=leaders("rank_all"),
            trending=leaders("trending"),
            gainers=leaders("gainers"),
            losers=leaders("losers"),
            categories={k: leaders("rank_category", k) for k in categories},
        ),
    )
    save(dest / "index.json", c.Index(**meta, topics=entries), 1_000_000)
    save(
        dest / "meta/freshness.json",
        c.Freshness(
            schema_version=1,
            latest_complete_date=day,
            generated_at=utcnow(),
            run_id=run_id,
            git_sha=git_sha(),
            topic_count=len(entries),
            missing_topic_count=sum(e.stats.latest_views is None for e in entries),
        ),
    )


def export(settings: Settings, out: Path, run_id: str) -> None:
    day, _ = gate(settings, settings.lake_root)
    parent = out / "data"
    try:
        parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=parent) as tmp:
            stage = Path(tmp) / "v1"
            with duckdb.connect() as db:
                attach(db, settings.lake_root)
                render(db, stage, day, run_id)
            promote([(stage, parent / "v1")])
    except (duckdb.Error, OSError, ValueError, KeyError, TypeError) as exc:
        raise DataQualityError(str(exc)) from exc
