from datetime import timedelta

from wikitrends.http.attempt import RequestLogRow
from wikitrends.lake.local import LocalLake
from wikitrends.lake.table import read_table
from wikitrends.ops.dq_results import DqResult, write_results
from wikitrends.ops.gap_ledger import GapKey, GapLedger
from wikitrends.ops.request_log import write_requests
from wikitrends.runctx import new_run_id, utcnow


def test_ops(lake: LocalLake) -> None:
    now = utcnow()
    run = new_run_id()
    ledger = GapLedger(run)
    key = GapKey("top_api", "en.wikipedia", now.date())
    ledger.record(key, now, success=False)
    ledger.save(lake)
    fresh = GapLedger(new_run_id(), lake)
    assert fresh.due(now, 1) == []
    assert fresh.due(now + timedelta(hours=1), 1) == [key]
    fresh.record(key, now + timedelta(hours=1), success=True)
    fresh.save(lake)
    assert GapLedger(run, lake).state()[key].status == "closed"
    row = DqResult(run, now, "volume", key.project, key.date, "test", "warning", True, 1, 2, "")
    assert len(read_table(lake.path(write_results(lake, run, [row])))) == 1
    attempt = RequestLogRow(run, now, "group", "source", "key", "private", "hash", 1)
    logged = read_table(lake.path(write_requests(lake, run, [attempt])))
    assert logged[0][5] == "hash" and "private" not in logged[0]
    import pytest

    with pytest.raises(ValueError):
        write_requests(lake, "another", [attempt])
    with pytest.raises(ValueError):
        write_results(lake, "another", [row])
    with pytest.raises(ValueError):
        fresh.append(ledger.events[0])


def test_empty_ledger(lake: LocalLake) -> None:
    run = new_run_id()
    GapLedger(run).save(lake)
    assert GapLedger(run, lake).state() == {}
