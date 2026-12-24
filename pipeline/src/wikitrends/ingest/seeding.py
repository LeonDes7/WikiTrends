"""Deterministic, project-scoped topic candidates."""

import gzip
import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import astuple, dataclass
from datetime import timedelta
from pathlib import Path

import yaml

from wikitrends.errors import ConfigError
from wikitrends.lake.local import LocalLake
from wikitrends.lake.table import read_table, write_table
from wikitrends.runctx import utcnow
from wikitrends.sources.contracts import SourceRecord, Top
from wikitrends.sources.mediawiki import Metadata
from wikitrends.sources.wikidata import entities, wdqs

SCHEMA = """schema_version integer,project varchar,qid varchar,title varchar,category varchar,
reason varchar,redirects varchar[],former_titles varchar[],material_redirects varchar[]"""


@dataclass(frozen=True)
class Candidate:
    project: str
    qid: str
    title: str
    category: str
    reason: str
    redirects: tuple[str, ...] = ()
    former_titles: tuple[str, ...] = ()
    material_redirects: tuple[str, ...] = ()


def merge(
    seeds: Sequence[Candidate],
    discovered: Sequence[Candidate],
    added: Sequence[Candidate],
    removed: set[str],
) -> list[Candidate]:
    result = {(c.project, c.qid): c for c in [*discovered, *seeds, *added] if c.qid not in removed}
    return [result[k] for k in sorted(result)]


def material(
    title: str, redirects: Sequence[str], views: Counter[str], threshold: float
) -> tuple[str, ...]:
    total = views[title] + sum(views[t] for t in redirects)
    return tuple(t for t in redirects if total and views[t] / total >= threshold)


def discovery(meta: Metadata, project: str, namespaces: set[str]) -> list[Candidate]:
    from wikitrends.sources.titles import is_main_namespace  # noqa: PLC0415

    titles: set[str] = set()
    lake = meta.writer.lake
    for key in lake.iter_keys(f"bronze/top_api/project={project}/"):
        with gzip.open(lake.path(key)) as stream:
            for line in stream:
                record = SourceRecord.model_validate_json(line)
                if (
                    record.outcome != "stored"
                    or record.logical_key.split("|")[-1]
                    < (utcnow().date() - timedelta(days=90)).isoformat()
                ):
                    continue
                titles.update(
                    r.article
                    for r in Top.model_validate(record.body).items[0].articles
                    if is_main_namespace(r.article, namespaces)
                )
    return [
        Candidate(
            project,
            str(p.pageprops["wikibase_item"]),
            p.title.replace(" ", "_"),
            "discovery",
            "recent top",
        )
        for p in meta.resolve(project, sorted(titles))
        if p.ns == 0 and p.pageprops and p.pageprops.get("wikibase_item")
    ]


def seed(meta: Metadata, project: str, config: Path, threshold: float) -> list[Candidate]:
    categories = yaml.safe_load((config / "categories.yaml").read_text(encoding="utf-8"))[
        "categories"
    ]
    mapping: dict[str, str] = {}
    for category, rule in categories.items():
        qid = rule["class"]
        if not re.fullmatch(r"Q[0-9]+", qid):
            raise ConfigError("invalid category class")
        query = f"""SELECT DISTINCT ?item ?count WHERE {{
            ?item wdt:P31 wd:{qid}; wikibase:sitelinks ?count .
            ?article schema:about ?item; schema:isPartOf <https://{project}.org/> .
        }} ORDER BY DESC(?count) ?item LIMIT {int(rule["cap"])}"""
        for row in wdqs(meta, query):
            mapping.setdefault(row["item"]["value"].split("/")[-1], category)
    site = project.replace(".wikipedia", "wiki")
    seeds = [
        Candidate(
            project,
            e.id,
            str(e.sitelinks[site]["title"]).replace(" ", "_"),
            mapping[e.id],
            "wikidata",
        )
        for e in entities(meta, list(mapping), [project])
        if site in e.sitelinks
    ]
    additions = []
    removed: set[str] = set()
    for path in sorted((config / "topics").glob("*.yaml")):
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        if data.get("project", project) == project:
            removed.update(data.get("remove", []))
            for row in data.get("add", []):
                additions.append(
                    Candidate(
                        project,
                        row["qid"],
                        row["title"],
                        row.get("category", "manual"),
                        "manual",
                        former_titles=tuple(row.get("former_titles", [])),
                    )
                )
    lake = meta.writer.lake
    views: Counter[str] = Counter()
    keys = [
        k
        for k in lake.iter_keys(f"bronze/dump_daily/project={project}/")
        if k.endswith("extract.parquet")
    ]
    for key in keys[-7:]:
        for r in read_table(lake.path(key)):
            views[str(r[4])] += int(str(r[7]))
    result = []
    for c in merge(seeds, discovery(meta, project, meta.namespaces(project)), additions, removed):
        redirects = tuple(meta.redirects_to(project, c.title))
        result.append(
            Candidate(
                project,
                c.qid,
                c.title,
                c.category,
                c.reason,
                redirects,
                c.former_titles,
                material(c.title, redirects, views, threshold),
            )
        )
    path = lake.path(f"bronze/seeds/run={meta.writer.run_id}/candidates.parquet")
    write_table(path, SCHEMA, [(1, *astuple(r)) for r in result])
    return result


def tracked(lake: LocalLake, project: str, *, all_redirects: bool = False) -> set[str]:
    for key in reversed(list(lake.iter_keys("bronze/seeds/"))):
        rows = [r for r in read_table(lake.path(key)) if r[1] == project]
        if rows:
            result = set()
            for r in rows:
                result.add(str(r[3]))
                for values in [r[6 if all_redirects else 8], r[7]]:
                    if isinstance(values, list):
                        result.update(str(x) for x in values)
            return result
    return set()
