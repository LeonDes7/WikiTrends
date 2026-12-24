from hypothesis import given, settings
from hypothesis import strategies as st

from wikitrends.ingest.seeding import Candidate, merge

ids = st.sets(st.integers(1, 20))


@settings(max_examples=100)
@given(ids, ids, ids, ids)
def test_property_11_merge(a: set[int], b: set[int], c: set[int], d: set[int]) -> None:
    def group(values: set[int], reason: str) -> list[Candidate]:
        return [Candidate("en.wikipedia", str(i), "X", "Y", reason) for i in values]

    result = merge(group(a, "seed"), group(b, "discovered"), group(c, "added"), {str(i) for i in d})
    assert len(result) == len((a | b | c) - d)
    assert {int(r.qid) for r in result} == (a | b | c) - d
    assert all(r.reason and (int(r.qid) not in c or r.reason == "added") for r in result)
