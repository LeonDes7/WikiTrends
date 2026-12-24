from datetime import date

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from wikitrends.sources import contracts as c

DAY = date(2020, 1, 1)
PROJECT = "en.wikipedia"


@settings(max_examples=100, deadline=None)
@given(st.text(min_size=1), st.integers(1, 10**9))
def test_property_4_payload_validation(title: str, views: int) -> None:
    item = {
        "project": PROJECT,
        "access": "all-access",
        "article": title,
        "agent": "user",
        "granularity": "daily",
        "timestamp": "2020010100",
        "views": views,
    }

    def check(row: dict[str, object]) -> None:
        c.history({"items": [row]}, PROJECT, title, "user", start=DAY, end=DAY)

    check(item)
    for field, bad in [
        ("project", "invalid"),
        ("article", title + "!"),
        ("agent", "bot"),
        ("granularity", "monthly"),
        ("timestamp", "2020010200"),
        ("views", -1),
        ("views", 1.5),
        ("views", True),
    ]:
        with pytest.raises(ValueError):
            check({**item, field: bad})
    row = {"article": title, "rank": 2, "views": views}
    other = {"article": title + "!", "rank": 3, "views": views - 1}
    day = {
        "project": PROJECT,
        "access": "all-access",
        "year": "2020",
        "month": "01",
        "day": "01",
        "articles": [row, other],
    }
    c.top({"items": [day]}, PROJECT, DAY)
    for change in [
        {"day": "02"},
        {"project": "xx"},
        {"articles": [row, row]},
        {"articles": [row, {**other, "rank": 1}]},
        {"articles": [row, {**other, "views": views + 1}]},
        {"articles": [row] * 1001},
    ]:
        with pytest.raises(ValueError):
            c.top({"items": [{**day, **change}]}, PROJECT, DAY)


def test_extra_fields_and_aggregate() -> None:
    item = {
        "project": PROJECT,
        "access": "all-access",
        "agent": "user",
        "granularity": "daily",
        "timestamp": "2020010100",
        "views": 0,
        "extra": "keep",
    }
    assert c.aggregate({"items": [item]}, PROJECT, DAY, "user") == 0
    assert item["extra"] == "keep"
    with pytest.raises(ValueError):
        c.aggregate({"items": [item]}, PROJECT, DAY, "bot")
    with pytest.raises(ValueError):
        c.check_day(date(2015, 1, 1))
