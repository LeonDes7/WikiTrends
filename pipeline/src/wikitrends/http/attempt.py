"""Attempt metadata and immutable range checks."""

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from urllib.parse import urlsplit

from wikitrends.runctx import utcnow


@dataclass
class RequestLogRow:
    run_id: str
    ts: datetime
    rate_group: str
    source: str
    logical_key: str
    url: str
    url_hash: str
    attempt: int
    status: int | None = None
    bytes: int = 0
    latency_ms: int = 0
    outcome: str = "error"
    error_class: str | None = None


def cacheable(key: str, url: str) -> bool:
    end = (
        key.rsplit("|", 1)[-1].strip() if key else urlsplit(url).path.rstrip("/").rsplit("/", 1)[-1]
    )
    try:
        return date.fromisoformat(end) < utcnow().date() - timedelta(days=2)
    except ValueError:
        return False
