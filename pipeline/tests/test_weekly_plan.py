from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest
import yaml
from hypothesis import given
from hypothesis import strategies as st

from wikitrends.weekly.plan import WEEK, days, monday, status, window
from wikitrends.weekly.settings import PROFILE, ROOT, enabled, guard, store


def test_isolation(tmp_path: Path):
    assert not enabled()
    assert PROFILE.min_articles_per_day == 900
    for path in (ROOT / ".github/workflows").glob("v2-*.yml"):
        expected = {"workflow_dispatch"}
        if path.name == "v2-weekly.yml":
            expected.add("schedule")
        if path.name == "v2-deploy.yml":
            expected.add("workflow_call")
        assert set(yaml.safe_load(path.read_text())[True]) == expected
    assert store(tmp_path).latest_valid() is None


@given(st.text())
def test_reject_v1(suffix):
    with pytest.raises(ValueError):
        guard("lake-" + suffix)


@given(
    st.dates(min_value=date(2016, 1, 1), max_value=date(2030, 1, 1)),
    st.integers(0, 7),
    st.integers(-3600, 3600),
)
def test_window(day, count, offset):
    start = monday(day)
    now = datetime.combine(start + WEEK, datetime.min.time(), UTC) + timedelta(
        hours=72, seconds=offset
    )
    weeks = window(now)
    assert len(set(weeks)) == 54 and weeks[-1] == (start if offset >= 0 else start - WEEK)
    assert days(start)[-1].weekday() == 6
    expected = (
        "complete"
        if count == 7
        else "pending"
        if offset < 0
        else "incomplete"
        if count >= 5
        else "withheld"
    )
    assert status(start, set(days(start)[:count]), now) == expected
