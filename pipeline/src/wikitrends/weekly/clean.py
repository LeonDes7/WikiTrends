import datetime as dt
from collections.abc import Iterable
from typing import Literal

from pydantic import BaseModel

from wikitrends.sources import contracts as c
from wikitrends.sources.titles import is_main_namespace, title_key

from .collect import Day
from .settings import PROJECT, config


class Rules(BaseModel):
    case_rule: str
    namespaces: list[str]
    titles: list[str]


RULES = Rules.model_validate(config("exclusions.yaml"))


def key(title: str) -> str:
    return title_key(PROJECT, title, RULES.case_rule)


EXCLUDED = {key(title) for title in RULES.titles}


class Observation(BaseModel):
    schema_version: Literal[1] = 1
    date: dt.date
    title_key: str
    rank_published: int
    views: int
    excluded: bool
    exclusion_reason: str | None
    duplicate_resolved: bool
    source_run_id: str


def reason(title: str) -> str | None:
    if title == "Main_Page":
        return "main_page"
    if title == "-":
        return "dash"
    if ":" in title and not is_main_namespace(title, RULES.namespaces):
        return "namespace"
    return "listed" if title in EXCLUDED else None


def clean(records: Iterable[Day]) -> list[Observation]:
    result: dict[tuple[dt.date, str], Observation] = {}
    for record in sorted(records, key=lambda r: (r.requested_at, r.run_id, r.model_dump_json())):
        if record.status != "stored":
            continue
        previous = {key(title) for title in record.previous_titles}
        for row in c.top(record.payload, PROJECT, record.date).articles:
            title = key(row.article)
            identity = (record.date, title)
            why = reason(title)
            result[identity] = Observation(
                date=record.date,
                title_key=title,
                rank_published=row.rank,
                views=row.views,
                excluded=why is not None,
                exclusion_reason=why,
                duplicate_resolved=identity in result or title in previous,
                source_run_id=record.run_id,
            )
    return [result[k] for k in sorted(result)]
