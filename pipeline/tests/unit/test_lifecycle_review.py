from datetime import timedelta

from wikitrends.ingest.compact import expired
from wikitrends.ops.gap_ledger import GapKey, GapLedger
from wikitrends.runctx import utcnow
from wikitrends.sources.contracts import Payload, warn_extra


def test_keep_provenance_and_bound_retries() -> None:
    now = utcnow()
    prefix = "bronze/dump_daily/project=en.wikipedia/date=2020-01-01/"
    assert expired(prefix + "extract.parquet", now.date(), 30)
    assert not expired(prefix + "_source.json", now.date(), 30)
    ledger = GapLedger("test")
    key = GapKey("top_api", "en.wikipedia", now.date())
    for _ in range(5):
        ledger.record(key, now, success=False)
    assert ledger.due(now + timedelta(days=7), 1) == [key]
    ledger.record(key, now + timedelta(days=7), success=False)
    assert not ledger.due(now + timedelta(days=15), 1)
    assert ledger.state()[key].status == "persistent"


def test_warn_once_per_schema() -> None:
    warn_extra.cache_clear()
    for i in range(3):
        Payload.model_validate({"novel_field": i})
    assert warn_extra.cache_info().hits == 2
