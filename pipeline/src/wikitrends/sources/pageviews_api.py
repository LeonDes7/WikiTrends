"""Request metadata and history retrieval. Request errors remain distinct from missing data."""

from collections.abc import Callable
from datetime import date, timedelta
from typing import Literal

from wikitrends.bronze.writer import BronzeWriter
from wikitrends.errors import BudgetExhaustedError, UpstreamError
from wikitrends.http import WikimediaClient
from wikitrends.runctx import utcnow
from wikitrends.sources import contracts as c
from wikitrends.sources.titles import encode_path_title

_NOT_FOUND = 404
BASE = "https://wikimedia.org/api/rest_v1/metrics/pageviews"
Source = Literal["pageviews_api", "top_api", "aggregate_api", "mediawiki", "wikidata"]
Outcome = Literal["stored", "no_data", "contract_violation", "failed"]


def fetch(
    client: WikimediaClient,
    writer: BronzeWriter,
    *,
    source: Source,
    project: str | None,
    url: str,
    key: str,
    validate: Callable[[object], object],
    refresh: bool = False,
) -> c.SourceRecord:
    requested = utcnow()
    if refresh:
        client.invalidate(url)
    body: dict[str, object] | str | None = None
    outcome: Outcome = "failed"
    try:
        result = client.get(url, logical_key=key, source=source, immutable=not refresh)
    except BudgetExhaustedError:
        writer.flush()
        raise
    except UpstreamError:
        last = client.request_log[-1]
        status, attempts, latency = last.status or 0, last.attempt, last.latency_ms
    else:
        status, attempts = result.status or 0, result.attempts
        latency = 0 if result.from_cache else client.request_log[-1].latency_ms
        if status == _NOT_FOUND:
            outcome = "no_data"
        else:
            body = result.body.decode("utf-8", errors="replace")
            if result.ok:
                try:
                    decoded = result.json()
                    if isinstance(decoded, dict):
                        body = decoded
                    validate(decoded)
                except ValueError:
                    client.invalidate(url)
                    outcome = "contract_violation"
                else:
                    outcome = "stored"
    record = c.SourceRecord(
        source=source,
        logical_key=key,
        project=project,
        url=url,
        status=status,
        outcome=outcome,
        requested_at=requested,
        attempts=attempts,
        latency_ms=latency,
        run_id=writer.run_id,
        body=body,
    )
    writer.add(record)
    return record


def fetch_history(
    client: WikimediaClient,
    writer: BronzeWriter,
    project: str,
    title: str,
    *,
    start: date = c.FIRST_DAY,
    end: date | None = None,
    agent: str = "user",
    refresh: bool = False,
) -> c.SourceRecord:
    last = end or utcnow().date() - timedelta(days=1)
    if c.check_day(start) > c.check_day(last):
        raise ValueError("inverted date range")
    key = f"pageviews_api|{project}|{agent}|{title}|{start:%Y%m%d}|{last:%Y%m%d}"
    url = f"{BASE}/per-article/{project}/all-access/{agent}/"
    url += f"{encode_path_title(title)}/daily/{start:%Y%m%d}/{last:%Y%m%d}"
    if not refresh and writer.index.missing_final("pageviews_api", project, key):
        return c.SourceRecord(
            source="pageviews_api",
            logical_key=key,
            project=project,
            url=url,
            status=404,
            outcome="no_data",
            requested_at=utcnow(),
            attempts=0,
            latency_ms=0,
            run_id=writer.run_id,
            body=None,
        )
    return fetch(
        client,
        writer,
        source="pageviews_api",
        project=project,
        url=url,
        key=key,
        refresh=refresh,
        validate=lambda obj: c.history(obj, project, title, agent, start=start, end=last),
    )
