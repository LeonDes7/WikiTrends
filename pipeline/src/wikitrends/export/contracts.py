"""Run python -m wikitrends.export.contracts to regenerate the public schemas."""

import json
from datetime import date, datetime
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, NonNegativeInt, PositiveInt

Slug = Annotated[str, Field(pattern="^[a-z0-9-]+$")]


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, strict=True)


class Universe(Contract):
    schema_version: Literal[1]
    universe: Literal["tracked_topics"]
    size: PositiveInt
    as_of: date


class Stats(Contract):
    latest_views: NonNegativeInt | None
    pct_1d: float | None
    pct_7d: float | None
    pct_30d: float | None
    pct_yoy: float | None
    delta_7d: int | None
    peak_views: NonNegativeInt | None
    peak_date: date | None
    avg_daily: float | None
    rank_all: PositiveInt | None
    rank_category: PositiveInt | None


class Entry(Contract):
    slug: Slug
    category: str
    label: str
    stats: Stats
    sparkline: list[NonNegativeInt | None] = Field(min_length=30, max_length=30)


class Index(Universe):
    topics: list[Entry]


class Home(Universe):
    most_viewed: list[Slug] = Field(max_length=20)
    trending: list[Slug] = Field(max_length=20)
    gainers: list[Slug] = Field(max_length=20)
    losers: list[Slug] = Field(max_length=20)
    categories: dict[str, Annotated[list[Slug], Field(max_length=5)]]


class Daily(Contract):
    start: date | None
    views: list[NonNegativeInt | None]


class Period(Contract):
    start: date
    views: NonNegativeInt | None
    complete: bool


class Topic(Universe):
    qid: str
    title: str
    former_titles: list[str]
    wiki_url: str
    slug: Slug
    label: str
    category: str
    stats: Stats
    daily: Daily
    weekly: list[Period]
    monthly: list[Period]


class Freshness(Contract):
    schema_version: Literal[1]
    latest_complete_date: date
    generated_at: datetime
    run_id: str
    git_sha: str
    topic_count: PositiveInt
    missing_topic_count: NonNegativeInt


SCHEMAS = Path(__file__).resolve().parents[4] / "schemas"
FILES: dict[str, type[BaseModel]] = {
    "freshness": Freshness,
    "index": Index,
    "home": Home,
    "topic": Topic,
}


def schema(model: type[BaseModel]) -> str:
    return json.dumps(model.model_json_schema(), indent=2, sort_keys=True) + "\n"


if __name__ == "__main__":
    SCHEMAS.mkdir(exist_ok=True)
    for name, model in FILES.items():
        (SCHEMAS / f"{name}.schema.json").write_text(schema(model), encoding="utf8")
