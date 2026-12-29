"""Date-scoped quality gates and daily source reconciliation."""

from collections import Counter
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from wikitrends.errors import DataQualityError, UpstreamError
from wikitrends.ingest import decision, plan, seeding, validate
from wikitrends.ingest.backfill import Session
from wikitrends.lake.table import read_table
from wikitrends.ops.dq_results import DqResult
from wikitrends.runctx import utcnow
from wikitrends.sources import contracts as c
from wikitrends.sources import dumps
from wikitrends.sources.aggregate_api import fetch_total
from wikitrends.sources.pageviews_api import fetch_history
from wikitrends.sources.top_api import fetch_day


def prior_days(s: Session, p: str, day: date) -> list[c.DumpProvenance]:
    prefix = f"bronze/dump_daily/project={p}/date="
    keys = [
        k
        for k in s.lake.iter_keys(prefix)
        if k.endswith("_source.json") and k < prefix + day.isoformat()
    ]
    return [c.DumpProvenance.model_validate_json(s.lake.read_bytes(k)) for k in keys[-7:]]


def flag(
    s: Session,
    p: str,
    day: date,
    name: str,
    *,
    passed: bool = False,
    detail: str = "",
    severity: str = "warning",
) -> None:
    s.results.append(
        DqResult(s.run, utcnow(), name, p, day, "day", severity, passed, None, None, detail)
    )


def extract(s: Session, p: str, day: date, titles: set[str]) -> list[c.ExtractRow] | None:
    with dumps.download_day(s.client, day) as data, TemporaryDirectory() as folder:
        if not data:
            return None
        path = Path(folder) / "extract.parquet"
        ns = s.meta.namespaces(p)
        case = str(s.meta.sites[p].namespaces["0"].get("case", "first-letter"))
        meta, _ = dumps.extract_day(
            data, day, p, titles, path, settings=s.cfg, run_id=s.run, namespaces=ns, case_rule=case
        )
        rows = [
            c.ExtractRow.model_validate(
                dict(zip(c.ExtractRow.model_fields, (*row[:9], *row[10:], row[9]), strict=True))
            )
            for row in read_table(path)
        ]
        known = validate.anomalies(s.settings.resolve_path(Path("config/known_anomalies.yaml")))
        checks = validate.validate(
            rows,
            meta,
            p,
            day,
            settings=s.cfg,
            prior=prior_days(s, p, day),
            aggregate=fetch_total(s.client, s.writer, p, day),
            known=(p, day) in known,
        )
        s.results.extend(checks)
        if not validate.accept(s.writer, p, day, path, meta, results=checks):
            raise DataQualityError("rejected extract")
        return rows


COMPLETENESS = 0.95
SAMPLE_SIZE = 20


def compare(
    s: Session, p: str, day: date, titles: set[str], rows: list[c.ExtractRow] | None, *, api: bool
) -> bool:
    totals: Counter[str] = Counter()
    for r in rows or []:
        totals[r.title_key] += r.daily_total
    ordered = sorted(titles)
    if ordered:
        offset = day.toordinal() * 20 % len(ordered)
        ordered = ordered[offset:] + ordered[:offset]
    primary = seeding.primary_titles(s.lake, p) if not s.cfg.use_dumps else set()
    observed = 0
    available = True
    for i, t in enumerate(ordered if api else ordered[:20]):
        s.tick()
        record = fetch_history(
            s.client,
            s.writer,
            p,
            t,
            start=max(c.FIRST_DAY, day - timedelta(days=2)),
            end=day,
            agent=s.cfg.agent,
            refresh=True,
        )
        if record.outcome != "stored":
            if record.outcome != "no_data":
                available = False
            continue
        values = {r.day: r.views for r in c.History.model_validate(record.body).items}
        observed += int(t in primary and day in values)
        if i < SAMPLE_SIZE and rows is not None and day in values and totals.get(t) != values[day]:
            flag(s, p, day, "comparison", detail=t)
    if not s.cfg.use_dumps:
        return bool(primary) and observed / len(primary) >= COMPLETENESS
    return available


def refresh_top(s: Session, p: str, rows: list[c.ExtractRow]) -> None:
    ranked = {r.title_key for r in rows if r.rank_all_access is not None}
    new = sorted(t for t in ranked if f"{p}|{t}" not in s.seen)[: s.refresh_left]
    if new:
        s.meta.resolve(p, new)
        s.refresh_left -= len(new)
        s.new_titles.update(f"{p}|{t}" for t in new)
        s.seen.update(s.new_titles)


def process(s: Session, p: str, day: date, *, primary: str, final: bool) -> tuple[str, str]:
    titles = seeding.tracked(s.lake, p, include_material=s.cfg.use_dumps)
    if not s.cfg.use_dumps:
        ok = compare(s, p, day, titles, None, api=True)
        return "api", "ingested" if ok else "not_available"
    rows = extract(s, p, day, seeding.tracked(s.lake, p, all_redirects=True))
    if rows is None and primary == "dump_daily" and not final:
        return "dump", "not_available"
    use_api = primary == "pageviews_api" or rows is None
    if not compare(s, p, day, titles, rows, api=use_api) and use_api:
        if final and rows is not None and primary == "pageviews_api":
            return "dump", "fallback"
        return "api", "not_available"
    if rows:
        refresh_top(s, p, rows)
    if primary == "dump_daily" and rows is None:
        return "api", "fallback"
    return ("api" if use_api else "dump"), "ingested"


def daily(s: Session, p: str, *, final: bool = False) -> None:
    primary = decision.primary(s.settings.resolve_path(Path("config/source_decision.yaml")))
    previous = plan.history(s.lake, p)
    yesterday = utcnow().date() - timedelta(days=1)
    latest = dumps.probe_latest(s.client, yesterday) if s.cfg.use_dumps else yesterday
    if final:
        latest = yesterday
    for day in plan.target_dates(previous, latest, s.cfg.max_catchup_days) if latest else []:
        s.tick()
        try:
            source, status = process(s, p, day, primary=primary, final=final)
        except (DataQualityError, UpstreamError, ValueError) as exc:
            flag(s, p, day, "failed", detail=str(exc), severity="error")
            source, status = primary, "failed"
            s.summary["failed"] += 1
        if status == "ingested" and previous.get(day) == "fallback":
            flag(s, p, day, "reconciled", passed=True)
        s.days.append((s.run, utcnow(), p, day, source, status))
    for key in s.gaps.due(utcnow(), 50):
        fetch_day(s.client, s.writer, s.gaps, key.project, key.date, refresh=True)
