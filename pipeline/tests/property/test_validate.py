from hypothesis import given, settings
from hypothesis import strategies as st
from tests.integration.test_ingest_dq import DAY, META, ROW, P

from wikitrends.config import IngestSettings
from wikitrends.ingest.validate import validate


@settings(max_examples=100)
@given(st.lists(st.integers(0, 100000)))
def test_property_14_validation_preserves_rows(counts: list[int]) -> None:
    rows = [ROW.model_copy(update={"daily_total": n}) for n in counts]
    original = [r.model_copy(deep=True) for r in rows]
    validate(rows, META, P, DAY, settings=IngestSettings())
    assert rows == original
