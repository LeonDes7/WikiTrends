from urllib.parse import unquote

from hypothesis import given, settings
from hypothesis import strategies as st

from wikitrends.sources.titles import encode_path_title, title_key


@settings(max_examples=100)
@given(st.text())
def test_property_3_title_encoding(raw: str) -> None:
    segment = encode_path_title(raw)
    assert unquote(segment) == raw
    assert not set(segment).intersection("/?#")


@settings(max_examples=100)
@given(st.text(), st.sampled_from(["first-letter", "case-sensitive"]))
def test_property_10_title_key_idempotence(raw: str, rule: str) -> None:
    key = title_key("en.wikipedia", raw, rule)
    assert " " not in key
    assert title_key("en.wikipedia", key, rule) == key
