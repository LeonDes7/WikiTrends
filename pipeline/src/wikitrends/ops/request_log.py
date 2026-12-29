"""Only the URL fingerprint is persisted in the ops table."""

from wikitrends.http.attempt import RequestLogRow
from wikitrends.lake.local import LocalLake
from wikitrends.lake.table import write_table

SCHEMA = """run_id varchar, ts timestamptz, rate_group varchar, source varchar, logical_key varchar,
url_hash varchar, status integer, attempt integer, bytes bigint, latency_ms bigint,
outcome varchar, error_class varchar"""


def write_requests(lake: LocalLake, run_id: str, rows: list[RequestLogRow]) -> str:
    key = f"ops/request_log/run={run_id}.parquet"
    if any(r.run_id != run_id for r in rows):
        raise ValueError("mixed run identifiers")
    write_table(
        lake.path(key),
        SCHEMA,
        [
            (
                r.run_id,
                r.ts,
                r.rate_group,
                r.source,
                r.logical_key,
                r.url_hash,
                r.status,
                r.attempt,
                r.bytes,
                r.latency_ms,
                r.outcome,
                r.error_class,
            )
            for r in rows
        ],
    )
    return key
