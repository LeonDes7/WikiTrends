from datetime import timedelta
from itertools import groupby

import pytest
from hypothesis import given
from hypothesis import strategies as st

from tests.test_weekly import NOW, START
from wikitrends.errors import DataQualityError
from wikitrends.weekly.clean import Observation, clean, reason
from wikitrends.weekly.collect import Day
from wikitrends.weekly.models import Board, Week
from wikitrends.weekly.plan import WEEK, days
from wikitrends.weekly.publish import expired, gate
from wikitrends.weekly.rank import movement, rank


def day(d=START, views=100, offset=0):
    return Day(
        date=d,
        status="stored",
        http_status=200,
        attempts=1,
        rows=900,
        object_key=None,
        requested_at=NOW + timedelta(seconds=offset),
        run_id=str(offset),
        payload={
            "items": [
                {
                    "year": f"{d:%Y}",
                    "month": f"{d:%m}",
                    "day": f"{d:%d}",
                    "access": "all-access",
                    "project": "en.wikipedia",
                    "articles": [
                        {
                            "article": "Cafe\u0301 test" if offset else "Caf\u00e9_test",
                            "views": views,
                            "rank": 37,
                        }
                    ],
                }
            ]
        },
    )


@given(st.lists(st.integers(0, 10000), min_size=2, max_size=12))
def test_dedup(values):
    records = [day(views=v, offset=i) for i, v in enumerate(values)]
    rows = clean(records)
    assert rows == clean(reversed(records))
    assert len(rows) == 1 and rows[0].duplicate_resolved
    assert rows[0].rank_published == 37 and rows[0].views == values[-1]


def test_exclusions():
    assert [reason(k) for k in ["Main_Page", "-", "Talk:Test", "Star_Trek:_Voyager"]] == [
        "main_page",
        "dash",
        "namespace",
        None,
    ]


@given(
    st.dictionaries(
        st.tuples(st.integers(0, 6), st.sampled_from(list("ABCDEFG"))),
        st.tuples(st.integers(1, 1000), st.integers(0, 10)),
        min_size=1,
        max_size=35,
    )
)
def test_reference(values):
    obs = [
        Observation(
            date=days(START)[i],
            title_key=t,
            rank_published=r,
            views=v,
            excluded=False,
            exclusion_reason=None,
            duplicate_resolved=False,
            source_run_id="a",
        )
        for (i, t), (r, v) in values.items()
    ]
    expected = []
    for title, group in groupby(sorted(obs, key=lambda o: o.title_key), lambda o: o.title_key):
        items = list(group)
        ranks = [r.rank_published for r in items]
        expected.append(
            (
                -sum(r.views for r in items),
                -len(items),
                min(ranks),
                round(sum(ranks) / len(items), 2),
                title,
            )
        )
    result = rank(START, obs[::-1])
    assert [
        (-r.observed_views, -r.observed_days, r.best_daily_rank, r.avg_daily_rank, r.article_id)
        for r in result
    ] == sorted(expected)
    assert [r.rank for r in result] == list(range(1, len(expected) + 1))


def board(start=START):
    records = [day(d) for d in days(start)]
    rows = rank(start, clean(records))
    week = Week(
        week_start=start,
        week_end=days(start)[-1],
        status="complete",
        observed_dates=list(days(start)),
        missing_dates=[],
        delayed_dates=[],
        published_at=NOW,
        revision=1,
        leaderboard_count=1,
        run_id="a",
        git_sha="a",
        left_censored=True,
    )
    return Board(week=week, records=rows)


@given(st.lists(st.sampled_from(["present", "absent", "gap"]), max_size=9))
def test_streak(sequence):
    history = {}
    for n, item in enumerate(sequence, 1):
        if item == "gap":
            continue
        previous = board(START - n * WEEK)
        if item == "absent":
            previous.records = []
        history[previous.week.week_start] = previous
    before = {k: b.model_dump_json() for k, b in history.items()}
    row = movement(board().records, history, {})[0]
    streak = 1
    for item in sequence:
        if item != "present":
            break
        streak += 1
    assert row.streak_weeks == streak
    assert row.streak_censored == (streak > len(sequence) or sequence[streak - 1] == "gap")
    assert before == {k: b.model_dump_json() for k, b in history.items()}
    if sequence and sequence[0] == "present":
        assert row.movement == "steady"
    elif sequence and sequence[0] == "absent":
        assert row.movement == (
            "returning" if "present" in sequence else "new" if len(history) >= 4 else "unknown"
        )
    else:
        assert row.previous_rank is None and "previous_week_unavailable" in row.flags


@given(st.sets(st.integers(0, 120), min_size=1))
def test_retention(offsets):
    starts = {START - n * WEEK for n in offsets}
    assert expired(starts, 62) == {d for d in starts if (max(starts) - d).days >= 434}


@pytest.mark.parametrize(
    "problem",
    [
        "rank",
        "duplicate_rank",
        "duplicate_id",
        "negative",
        "zero",
        "eight",
        "outside",
        "missing",
        "overflow",
    ],
)
def test_gate(problem):
    b = board()
    records = {d: day(d) for d in days(START)}
    obs = clean(records.values())
    row = b.records[0]
    if problem == "rank":
        row.rank = 2
    if problem == "duplicate_rank":
        b.records.append(row.model_copy(update={"article_id": "other"}))
    if problem == "duplicate_id":
        b.records.append(row.model_copy(update={"rank": 2}))
    if problem == "negative":
        row.observed_views = -1
    if problem == "zero":
        row.observed_days = 0
    if problem == "eight":
        row.observed_days = 8
    if problem == "outside":
        obs[0].date -= WEEK
    if problem == "missing":
        records.pop(START)
        b.week.observed_dates.remove(START)
        b.week.missing_dates = [START]
        b.week.status = "incomplete"
        row.observed_days = 6
    if problem == "overflow":
        b.records *= 1001
    b.week.leaderboard_count = len(b.records)
    with pytest.raises(DataQualityError):
        gate(b, records, obs)
