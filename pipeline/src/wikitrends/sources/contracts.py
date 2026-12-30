"""Versioned bronze records and additive Wikimedia response schemas."""

import datetime as dt
import logging
from datetime import datetime
from functools import lru_cache
from itertools import pairwise
from typing import Annotated, Literal, Self
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, model_validator

from wikitrends.logs import get_logger, log_event
from wikitrends.ops.metrics import incr
from wikitrends.runctx import utcnow

Count = Annotated[int, Field(ge=0)]
FIRST_DAY = dt.date(2015, 7, 1)


@lru_cache(maxsize=256)
def warn_extra(model: str, fields: tuple[str, ...]) -> None:
    log_event(
        get_logger("contracts"),
        "unknown_fields",
        level=logging.WARNING,
        model=model,
        fields=list(fields),
    )


class Payload(BaseModel):
    model_config = ConfigDict(strict=True, extra="allow")

    @model_validator(mode="after")
    def count_extra(self) -> Self:
        if self.model_extra:
            incr("unknown_fields", len(self.model_extra))
            warn_extra(type(self).__name__, tuple(sorted(self.model_extra)))
        return self


def check_day(day: dt.date) -> dt.date:
    if not FIRST_DAY <= day < utcnow().date():
        raise ValueError("day outside available history")
    return day


class Daily(Payload):
    project: str
    access: Literal["all-access"]
    agent: str
    granularity: Literal["daily"]
    timestamp: str = Field(pattern=r"^[0-9]{8}00$")
    views: Count

    @property
    def day(self) -> dt.date:
        return check_day(dt.date.fromisoformat(self.timestamp[:8]))


class Article(Daily):
    article: str


class History(Payload):
    items: list[Article] = Field(min_length=1)


class Aggregate(Payload):
    items: list[Daily] = Field(min_length=1, max_length=1)


class Ranked(Payload):
    article: str
    views: Count
    rank: int = Field(ge=1)


class TopDay(Payload):
    project: str
    access: Literal["all-access"]
    year: str
    month: str
    day: str
    articles: list[Ranked] = Field(max_length=1000)

    @model_validator(mode="after")
    def ordering(self) -> Self:
        rows = self.articles
        if any(not r.article.strip() or "|" in r.article for r in rows):
            raise ValueError("invalid top article identity")
        if len({r.article for r in rows}) != len(rows):
            raise ValueError("duplicate article")
        if any(a.rank > b.rank or a.views < b.views for a, b in pairwise(rows)):
            raise ValueError("invalid ranking")
        return self


class Top(Payload):
    items: list[TopDay] = Field(min_length=1, max_length=1)


def history(
    body: object, project: str, title: str, agent: str, *, start: dt.date, end: dt.date
) -> History:
    payload = History.model_validate(body)
    seen: set[dt.date] = set()
    for item in payload.items:
        if (
            (item.project, item.article, item.agent) != (project, title, agent)
            or not start <= item.day <= end
            or item.day in seen
        ):
            raise ValueError("unexpected history item")
        seen.add(item.day)
    return payload


def top(body: object, project: str, day: dt.date) -> TopDay:
    item = Top.model_validate(body).items[0]
    if (
        item.project != project
        or f"{item.year}-{item.month}-{item.day}" != check_day(day).isoformat()
    ):
        raise ValueError("unexpected top item")
    return item


def aggregate(body: object, project: str, day: dt.date, agent: str) -> int:
    item = Aggregate.model_validate(body).items[0]
    if (item.project, item.agent, item.day) != (project, agent, day):
        raise ValueError("unexpected aggregate item")
    return item.views


class Page(Payload):
    title: str
    ns: int
    pageid: int | None = None
    pageprops: dict[str, object] | None = None
    redirects: list[dict[str, object]] | None = None
    missing: bool | str = False


class Normalization(Payload):
    original: str = Field(alias="from")
    to: str
    fromencoded: bool = False


class Query(Payload):
    pages: list[Page] | dict[str, Page]
    normalized: list[Normalization] = Field(default_factory=list)
    redirects: list[dict[str, str]] = Field(default_factory=list)


class ActionResponse(Payload):
    batchcomplete: bool | str = False
    query: Query
    continuation: dict[str, str] | None = Field(default=None, alias="continue")


class Site(Payload):
    namespaces: dict[str, dict[str, object]]
    namespacealiases: list[dict[str, object]]


class SiteInfo(Payload):
    batchcomplete: bool | str = False
    query: Site


class Entity(Payload):
    id: str
    claims: dict[str, list[dict[str, object]]] = Field(default_factory=dict)
    sitelinks: dict[str, dict[str, object]] = Field(default_factory=dict)
    labels: dict[str, dict[str, str]] = Field(default_factory=dict)


class Entities(Payload):
    success: int = 1
    entities: dict[str, Entity]


class Bronze(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    schema_version: Literal[1] = 1


class SourceRecord(Bronze):
    source: Literal["pageviews_api", "top_api", "aggregate_api", "mediawiki", "wikidata"]
    logical_key: str
    project: str | None
    url: str
    status: int
    outcome: Literal["stored", "no_data", "contract_violation", "failed"]
    requested_at: datetime
    attempts: Count
    latency_ms: Count
    run_id: str
    body: dict[str, object] | str | None

    @model_validator(mode="after")
    def safe_record(self) -> Self:
        if urlsplit(self.url).username is not None:
            raise ValueError("credentials in source URL")
        if self.outcome == "no_data" and self.body is not None:
            raise ValueError("missing data requires a null body")
        return self


class ExtractRow(Bronze):
    project: str
    date: dt.date
    title_raw: str
    title_key: str
    page_id: int | None
    access_method: Literal["desktop", "mobile-web", "mobile-app"]
    daily_total: Count
    hourly: list[Count] = Field(min_length=24, max_length=24)
    selected_by: Literal["tracked", "top_n", "both"]
    rank_all_access: int | None
    main_namespace: bool


class DumpProvenance(Bronze):
    url: str
    bytes: Count
    sha256: str = Field(pattern="^[0-9a-f]{64}$")
    last_modified: str | None
    content_length: Count
    parser_version: str
    run_id: str
    rows_project_total: Count
    rows_malformed: Count
    rows_bad_utf8: Count
    rows_hourly_mismatch: Count
    views_user_total: Count
