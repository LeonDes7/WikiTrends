from hypothesis import given
from hypothesis import strategies as st

from wikitrends.ingest.seeding import Candidate, select_topics


@given(
    st.lists(st.integers(1, 30)),
    st.lists(st.integers(1, 30)),
    st.integers(1, 20),
    st.integers(1, 20),
)
def test_priority(a: list[int], b: list[int], limit: int, cap: int) -> None:
    manual = [Candidate("p", f"Q{i}", str(i), "a", "manual") for i in a]
    auto = [Candidate("p", f"Q{i}", str(i), "a", "auto") for i in b]
    result = select_topics(manual, auto, set(), {"a": cap}, limit)
    assert result == select_topics(manual[::-1], auto[::-1], set(), {"a": cap}, limit)
    assert len({x.qid for x in result}) == len(result) <= limit
    expected = sorted(set(manual))[:limit]
    assert result[: len(expected)] == expected
    assert len(result) == len(expected) + min(
        len(set(b) - set(a)), max(0, min(cap, limit) - len(expected))
    )
