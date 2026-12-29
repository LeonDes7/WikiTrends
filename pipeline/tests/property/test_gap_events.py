from datetime import timedelta

from hypothesis import given, settings
from hypothesis import strategies as st

from wikitrends.ops.gap_ledger import GapKey, GapLedger, fold
from wikitrends.runctx import utcnow


@settings(max_examples=100, deadline=None)
@given(st.lists(st.booleans(), min_size=1, max_size=50))
def test_property_5_gap_fold(outcomes: list[bool]) -> None:
    now = utcnow()
    key = GapKey("top_api", "en.wikipedia", now.date())
    ledger = GapLedger("test")
    count = 0
    for success in outcomes:
        ledger.record(key, now, success=success)
        count = 0 if success else count + 1
        state = fold(ledger.events).get(key)
        if success:
            assert state is None or (state.status == "closed" and state.next_retry_at is None)
        else:
            assert state and state.attempt == count
            assert state.status == ("persistent" if count >= 5 else "open")
            assert state.next_retry_at == now + timedelta(
                hours=[1, 6, 24, 72, 168][min(count, 5) - 1]
            )
