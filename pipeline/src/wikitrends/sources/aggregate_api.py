"""Project-wide daily totals, without substituting zero for missing values."""

from datetime import date

from wikitrends.bronze.writer import BronzeWriter
from wikitrends.http import WikimediaClient
from wikitrends.sources import contracts as c
from wikitrends.sources.pageviews_api import BASE, fetch


def fetch_total(
    client: WikimediaClient,
    writer: BronzeWriter,
    project: str,
    day: date,
    *,
    agent: str = "user",
    refresh: bool = False,
) -> int | None:
    c.check_day(day)
    url = f"{BASE}/aggregate/{project}/all-access/{agent}/daily/{day:%Y%m%d}/{day:%Y%m%d}"
    values: list[int] = []
    record = fetch(
        client,
        writer,
        source="aggregate_api",
        project=project,
        url=url,
        key=f"aggregate_api|{project}|{agent}|{day}",
        validate=lambda obj: values.append(c.aggregate(obj, project, day, agent)),
        refresh=refresh,
    )
    return values[0] if record.outcome == "stored" else None
