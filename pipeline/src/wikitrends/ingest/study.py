"""Opt-in reconciliation. No outcome is inferred from missing measurements."""

import hashlib
import os
from collections import defaultdict
from collections.abc import Callable, Iterable, Sequence
from datetime import date, timedelta
from math import ceil
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory

import duckdb
import yaml
from pydantic import BaseModel

from wikitrends.bronze.writer import BronzeWriter
from wikitrends.config import Settings
from wikitrends.errors import ConfigError, DataQualityError, UpstreamError
from wikitrends.http import WikimediaClient
from wikitrends.lake.local import LocalLake
from wikitrends.lake.table import write_table
from wikitrends.runctx import utcnow
from wikitrends.sources import dumps
from wikitrends.sources.mediawiki import Metadata
from wikitrends.sources.pageviews_api import BASE
from wikitrends.sources.titles import encode_path_title, title_key

EN = "en.wikipedia"
JA = "ja.wikipedia"
RENAME = ("Facebook,_Inc.", "Meta_Platforms")
MIN_API = 10
NOT_FOUND = 404
HOURLY_SAMPLE = 5
PAIR_TITLES = 20
ACCESSES = ["all-access", *sorted(dumps.ACCESS)]
SCHEMA = """project varchar, title varchar, stratum varchar, day date, access varchar,
hour integer, dump_views bigint, api_views bigint, page_ids varchar, spellings varchar"""
type Pair = tuple[str, str, str, date, str, int | None, int | None, int | None, str, str]


class Topic(BaseModel):
    project: str
    title: str
    stratum: str


def dates(last: date) -> list[date]:
    fixed = [
        "2026-11-30",
        "2026-12-01",
        "2026-03-08",
        "2026-03-29",
        "2020-04-15",
        "2021-10-27",
        "2021-10-28",
        "2021-10-29",
    ]
    return sorted(
        {*(date.fromisoformat(d) for d in fixed), *(last - timedelta(days=i) for i in range(7))}
    )


def metrics(pairs: Iterable[tuple[int | None, int | None]]) -> dict[str, float]:
    valid = [(d, a) for d, a in pairs if a is not None and a >= MIN_API and d is not None]
    if not valid:
        return {}
    errors = sorted(abs(d - a) / a for d, a in valid)
    return {
        "n": len(errors),
        "exact_match_share": errors.count(0) / len(errors),
        "median": median(errors),
        "p99": errors[ceil(0.99 * len(errors)) - 1],
        "bias": sum(d for d, _ in valid) / sum(a for _, a in valid) - 1,
    }


def select(
    pools: dict[str, list[str]], redirects: Callable[[str], Sequence[str]], seed: int
) -> list[Topic]:
    def order(t: str) -> str:
        return hashlib.sha256(f"{seed}|{t}".encode()).hexdigest()

    pairs = list(RENAME)
    for title in sorted(pools["high"], key=order):
        if len(pairs) >= PAIR_TITLES:
            break
        if title in pairs:
            continue
        for alias in sorted(redirects(title), key=order):
            if alias not in pairs and alias != title:
                pairs.extend([alias, title])
                break
    if len(pairs) != PAIR_TITLES:
        raise DataQualityError("insufficient redirect pairs")
    result = [Topic(project=EN, title=t, stratum="redirect") for t in pairs]
    for label, n in [("non_ascii", 10), ("high", 25), ("medium", 30), ("low", 25), ("ja", 10)]:
        project = JA if label == "ja" else EN
        used = {t.title for t in result if t.project == project}
        choices = sorted(set(pools[label]) - used, key=order)[:n]
        if len(choices) != n:
            raise DataQualityError(f"insufficient candidates: {label}")
        result.extend(Topic(project=project, title=t, stratum=label) for t in choices)
    return result


def pool(meta: Metadata, day: date, folder: Path) -> dict[str, list[str]]:
    output = {}
    with dumps.download_day(meta.client, day) as file:
        if not file:
            raise UpstreamError("sample dump unavailable")
        for project in [EN, JA]:
            path = folder / "sample.tsv"
            with path.open("w", encoding="utf-8") as f:
                dumps.stage(file.path, project, f, "first-letter", meta.namespaces(project))
            with duckdb.connect(
                config={"memory_limit": "1GB", "threads": 1, "temp_directory": str(folder)}
            ) as db:
                db.execute(
                    """create table totals as select k,sum(v) views from read_csv(?,
                delim='\t',quote='',escape='',header=false,auto_detect=false,
                columns={'t':'VARCHAR','k':'VARCHAR','id':'VARCHAR','a':'VARCHAR',
                'v':'BIGINT','h':'VARCHAR','main':'BOOLEAN'}) where main group by k""",
                    [str(path)],
                )
                if project == JA:
                    output["ja"] = [
                        r[0]
                        for r in db.execute(
                            "select k from totals order by sha256(k) limit 500"
                        ).fetchall()
                    ]
                    continue
                sql = {
                    "high": "select k from totals where views>=10000 "
                    "order by views desc,k limit 1000",
                    "medium": "select k from totals where views between 100 and 9999 "
                    "order by sha256(k) limit 500",
                    "low": "select k from totals where views between 1 and 99 "
                    "order by sha256(k) limit 500",
                    "non_ascii": "select k from totals where not regexp_matches(k,'^[ -~]*$') "
                    "order by sha256(k) limit 500",
                }
                for label, query in sql.items():
                    output[label] = [r[0] for r in db.execute(query).fetchall()]
    return output


def api(
    client: WikimediaClient, t: Topic, access: str, start: date, end: date, *, hourly: bool = False
) -> dict[str, int]:
    grain = "hourly" if hourly else "daily"
    prefix = f"{BASE}/per-article/{t.project}/{access}/user/{encode_path_title(t.title)}"
    url = (
        f"{prefix}/{grain}/{start:%Y%m%d}00/{end:%Y%m%d}23"
        if hourly
        else f"{prefix}/{grain}/{start:%Y%m%d}/{end:%Y%m%d}"
    )
    result = client.get(url, source="study", logical_key=url)
    if result.status == NOT_FOUND:
        return {}
    data = result.json() if result.ok else None
    if not isinstance(data, dict) or not isinstance(data.get("items"), list):
        raise UpstreamError("missing study response")
    values = {}
    for r in data["items"]:
        if (
            (r["article"], r["project"], r["access"], r["agent"], r["granularity"])
            != (t.title, t.project, access, "user", grain)
            or type(r["views"]) is not int
            or r["views"] < 0
        ):
            raise DataQualityError("unexpected study item")
        values[r["timestamp"]] = r["views"]
    return values


def compare_day(
    client: WikimediaClient,
    day: date,
    topics: list[Topic],
    values: dict[tuple[str, str, str], dict[str, int]],
    *,
    hourly: bool,
) -> list[Pair]:
    lookup = {(t.project, t.title) for t in topics}
    rows: dict[tuple[str, str], list[dumps.Row]] = defaultdict(list)
    with dumps.download_day(client, day) as data:
        if not data:
            raise UpstreamError(f"missing dump {day}")
        for raw in dumps.lines(data.path):
            if not raw.startswith((b"en.wikipedia ", b"ja.wikipedia ")):
                continue
            row = dumps.parse(raw)
            key = (row.project, title_key(row.project, row.title, "first-letter"))
            if key in lookup:
                rows[key].append(row)
    output: list[Pair] = []
    for i, t in enumerate(topics):
        found = rows[t.project, t.title]
        ids = "|".join(sorted({str(r.page_id) for r in found if r.page_id is not None}))
        names = "|".join(sorted({r.title for r in found}))
        for access in ACCESSES:
            selected = [r for r in found if access in ("all-access", r.access)]
            total = sum(r.views for r in selected) if selected else None
            actual = values[t.project, t.title, access].get(day.strftime("%Y%m%d00"))
            output.append(
                (t.project, t.title, t.stratum, day, access, None, total, actual, ids, names)
            )
            if hourly and i < HOURLY_SAMPLE:
                hours = api(client, t, access, day, day, hourly=True)
                for h in range(24):
                    observed = sum(r.hourly[h] for r in selected) if selected else None
                    output.append(
                        (
                            t.project,
                            t.title,
                            t.stratum,
                            day,
                            access,
                            h,
                            observed,
                            hours.get(f"{day:%Y%m%d}{h:02}"),
                            ids,
                            names,
                        )
                    )
    return output


def render(table: Path, report: Path) -> None:
    with duckdb.connect() as db:
        rows = db.read_parquet(str(table)).fetchall()
    if not rows:
        raise DataQualityError("empty comparison")
    groups: dict[tuple[str, str, str], list[tuple[int | None, int | None]]] = defaultdict(list)
    notes = []
    for _, title, label, day, access, h, d, a, ids, names in rows:
        for bucket in (label, "overall"):
            groups[bucket, access, "daily" if h is None else "hourly"].append((d, a))
        if h is None and access == "all-access" and (title in RENAME or "|" in names):
            notes.append(f"- {day} {title} · dump {d}, API {a}, IDs {ids}, spellings {names}")
    lines = [
        "# Dump/API comparison",
        "",
        "Only observed pairs with API ≥ 10 enter metrics. Missing observations remain missing.",
        "",
        "| Stratum | Access | Grain | n | Exact | Median | p99 | Bias | Missing |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for key, pairs in sorted(groups.items()):
        m = metrics(pairs)
        fields = [str(m.get(k, "—")) for k in ("n", "exact_match_share", "median", "p99", "bias")]
        lines.append("| " + " | ".join([*key, *fields, str(sum(None in p for p in pairs))]) + " |")
    lines.extend(
        [
            "",
            "## Rename and spelling observations",
            "",
            *notes,
            "",
            "Redirect attribution and omitted zero days require evidence beyond coincident counts. "
            "Review the raw pairs before recording a decision.",
        ]
    )
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")


def inputs(
    cfg: Settings, sample: Path, calendar: Path, client: WikimediaClient, folder: Path
) -> tuple[list[date], list[Topic]]:
    days = (
        [date.fromisoformat(str(x)) for x in yaml.safe_load(calendar.read_text())]
        if calendar.exists()
        else dates(utcnow().date() - timedelta(days=2))
    )
    if sample.exists():
        topics = [
            Topic.model_validate(x) for x in yaml.safe_load(sample.read_text(encoding="utf-8"))
        ]
    else:
        meta = Metadata(client, BronzeWriter(LocalLake(folder), client.run_id, cfg.ingest))
        topics = select(
            pool(meta, max(days), folder),
            lambda title: meta.redirects_to(EN, title),
            20261224,
        )
        sample.write_text(
            yaml.safe_dump([t.model_dump() for t in topics], allow_unicode=True),
            encoding="utf-8",
        )
    if not calendar.exists():
        calendar.write_text(yaml.safe_dump(days), encoding="utf-8")
    return days, topics


def export(root: Path, pairs: list[Pair], report: Path) -> None:
    table = root / "pairs.parquet"
    write_table(table, SCHEMA, pairs)
    with duckdb.connect() as db:
        db.read_parquet(str(table)).write_csv(str(root / "pairs.csv"), header=True)
    render(table, report)


def reconcile(cfg: Settings, sample: Path, calendar: Path) -> None:
    if os.getenv("WIKITRENDS_LIVE") != "1" or not os.getenv("WIKITRENDS_USER_AGENT__CONTACT"):
        raise ConfigError("study requires owner opt-in and a working contact")
    root = sample.parent
    root.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory() as folder, WikimediaClient(cfg) as client:
        days, topics = inputs(cfg, sample, calendar, client, Path(folder))
        values = {
            (t.project, t.title, a): api(client, t, a, min(days), max(days))
            for t in topics
            for a in ACCESSES
        }
        pairs = [
            pair
            for day in days
            for pair in compare_day(client, day, topics, values, hourly=day in days[-2:])
        ]
    export(root, pairs, cfg.resolve_path(Path("docs/benchmarks/dump-api-reconciliation.md")))
