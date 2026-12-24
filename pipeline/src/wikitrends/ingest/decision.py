"""Fail closed on incomplete study evidence."""

import datetime as dt
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from wikitrends.errors import ConfigError


class Measured(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    exact_match_share: float = Field(ge=0, le=1)
    p99_rel_diff: float = Field(ge=0)
    bias_overall: float
    bias_max_stratum: float
    redirect_behavior: Literal[
        "unknown", "target", "redirect", "both", "target_only", "redirect_only"
    ]


class Decision(BaseModel):
    schema_version: Literal[1]
    primary_daily_source: Literal["dump_daily", "pageviews_api"]
    study_commit: str = Field(pattern=r"^[a-f0-9]{7,40}$")
    decided_on: dt.date
    report: str = Field(min_length=1)
    measured: Measured


MIN_MATCH = 0.99
MAX_P99 = 0.01
MAX_BIAS = 0.001
MAX_STRATUM = 0.005


def decide(m: Measured) -> str:
    if (
        m.exact_match_share >= MIN_MATCH
        and m.p99_rel_diff <= MAX_P99
        and abs(m.bias_overall) <= MAX_BIAS
        and abs(m.bias_max_stratum) <= MAX_STRATUM
        and m.redirect_behavior != "unknown"
    ):
        return "dump_daily"
    return "pageviews_api"


def primary(path: Path) -> str:
    if not path.exists():
        return "pageviews_api"
    try:
        decision = Decision.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
    except (ValidationError, yaml.YAMLError) as exc:
        raise ConfigError("invalid source decision") from exc
    if decision.primary_daily_source != decide(decision.measured):
        raise ConfigError("decision conflicts with study thresholds")
    return decision.primary_daily_source
