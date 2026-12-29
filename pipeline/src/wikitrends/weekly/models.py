from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .plan import Status


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", revalidate_instances="always", allow_inf_nan=False)
    schema_version: Literal[1] = 1


class Leader(Contract):
    article_id: str = Field(min_length=1)
    page_id: int | None = None
    canonical_title: str
    resolution_status: Literal["resolved", "unresolved"] = "unresolved"
    week_start: date
    rank: int = Field(ge=1, le=1000)
    observed_views: int = Field(ge=0)
    observed_days: int = Field(ge=1, le=7)
    best_daily_rank: int = Field(ge=1)
    avg_daily_rank: float = Field(ge=1)
    previous_rank: int | None = None
    rank_delta: int | None = None
    movement: Literal["new", "returning", "rising", "falling", "steady", "unknown"] = "unknown"
    streak_weeks: int = Field(default=1, ge=1)
    streak_censored: bool = False
    flags: list[str] = Field(default_factory=list)


class Week(Contract):
    week_start: date
    week_end: date
    status: Status
    observed_dates: list[date]
    missing_dates: list[date]
    delayed_dates: list[date]
    published_at: datetime | None
    revision: int = Field(ge=1)
    leaderboard_count: int = Field(ge=0, le=1000)
    run_id: str
    git_sha: str
    left_censored: bool
    source: Literal["top_api"] = "top_api"


class Board(Contract):
    week: Week
    records: list[Leader] = Field(max_length=1000)


class Entry(Contract):
    week_start: date
    status: Status
    revision: int
    file: str


class Index(Contract):
    window_start: date | None
    window_end: date | None
    latest_week: date | None
    withheld_weeks: list[date]
    weeks: list[Entry] = Field(max_length=54)


SCHEMAS = {"leaderboard": Leader, "week": Week, "index": Index, "board": Board}
