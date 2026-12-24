"""Daily rankings and missing-date tracking."""

from datetime import date

from wikitrends.bronze.writer import BronzeWriter
from wikitrends.http import WikimediaClient
from wikitrends.ops.gap_ledger import GapKey, GapLedger
from wikitrends.runctx import utcnow
from wikitrends.sources import contracts as c
from wikitrends.sources.pageviews_api import BASE, fetch


def fetch_day(
    client: WikimediaClient,
    writer: BronzeWriter,
    ledger: GapLedger,
    project: str,
    day: date,
    *,
    refresh: bool = False,
) -> c.SourceRecord:
    c.check_day(day)
    url = f"{BASE}/top/{project}/all-access/{day:%Y/%m/%d}"
    record = fetch(
        client,
        writer,
        source="top_api",
        project=project,
        url=url,
        key=f"top_api|{project}|all-access|{day}",
        validate=lambda obj: c.top(obj, project, day),
        refresh=refresh,
    )
    if record.outcome in ("stored", "no_data"):
        ledger.record(GapKey("top_api", project, day), utcnow(), success=record.outcome == "stored")
    return record
