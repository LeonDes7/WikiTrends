import re
from pathlib import Path

import duckdb
from hypothesis import given, settings
from hypothesis import strategies as st

MODELS = Path(__file__).resolve().parents[3] / "warehouse/models/analytics"


def sql(name: str) -> str:
    text = (MODELS / f"{name}.sql").read_text(encoding="utf8")
    return re.sub(r"{{ ref\('([a-z_]+)'\) }}", r"\1", text)


@settings(deadline=None)
@given(
    st.lists(
        st.tuples(st.integers(1, 5), st.integers(1, 5), st.integers(1, 4), st.integers(0, 500)),
        min_size=1,
    )
)
def test_silver(records: list[tuple[int, int, int, int]]) -> None:
    with duckdb.connect() as db:
        db.execute(
            """create table raw as select 'A' title, unnest(?) as date,
             unnest(?) requested_at, unnest(?) as run_id, unnest(?) as views""",
            list(map(list, zip(*records, strict=True))),
        )
        query = re.sub("read_parquet.*", "raw", sql("stg_pageviews"))
        result = db.execute(query).fetchall()
        assert sorted((d, t, r, v) for _, d, v, t, r in result) == [
            max(x for x in records if x[0] == day) for day in sorted({x[0] for x in records})
        ]


@settings(deadline=None)
@given(st.lists(st.one_of(st.none(), st.integers(0, 500)), min_size=1), st.integers(0, 200))
def test_title_set(series: list[int | None], old: int) -> None:
    with duckdb.connect() as db:
        db.execute(
            """create table stg_pageviews as
            select 'A' title,i::date as date,v as views from
            (select date '2020-01-01'+unnest(range(?))::int i,unnest(?::int[]) v)
            where v is not null union all
            select 'B',date '2020-01-01'+unnest(range(?))::int,?""",
            [len(series), series, len(series), old],
        )
        db.execute("""create table stg_topics as select 'Q1' qid,'A' title,['B'] former_titles,
             'a' slug,'c' category,'u' wiki_url""")
        db.execute("create table dim_topic as " + sql("dim_topic"))
        result = db.execute(sql("int_topic_spine") + " order by 2").fetchall()
        start = next((i for i, v in enumerate(series) if v is not None), len(series))
        assert [v for _, _, v in result] == [None if v is None else v + old for v in series[start:]]


@given(
    st.lists(
        st.dictionaries(st.integers(1, 10), st.sampled_from(["A", "a!", "123", "_", "con"])),
        max_size=10,
    )
)
def test_slugs(sequence: list[dict[int, str]]) -> None:
    from wikitrends.warehouse.slugs import assign_slugs

    prior = {}
    for group in sequence:
        topics = {f"Q{k}": v for k, v in group.items()}
        result = assign_slugs(prior, topics)
        assert prior.items() <= result.items()
        assert len(set(result.values())) == len(result)
        assert all(re.fullmatch("[a-z0-9-]+", v) for v in result.values())
        prior = result


@settings(deadline=None)
@given(
    st.integers(0, 300),
    st.dictionaries(st.integers(0, 393), st.one_of(st.none(), st.integers(0, 500))),
)
def test_metrics(base: int, changes: dict[int, int | None]) -> None:
    from calendar import monthrange
    from collections import defaultdict
    from datetime import date, timedelta

    series = [changes.get(i, (base + i % 9)) for i in range(394)]
    end = date(2024, 3, 7)
    with duckdb.connect() as db:
        db.execute("create table dim_topic as select 'a' qid,'b' category")
        db.execute(
            """create table fct_topic_daily as select 'a' qid,
            date '2024-03-07'-unnest(range(394))::int as date,unnest(?::int[]) as views""",
            [series],
        )
        row = db.execute(sql("agg_topic_stats")).fetchone()

        def total(i: int, n: int) -> int | None:
            a = series[i : i + n]
            return None if None in a else sum(a)

        def pct(n: int, i: int) -> float | None:
            x, y = total(0, n), total(i, n)
            return x / y - 1 if x is not None and y is not None and y >= 100 * n else None

        observed = [x for x in series if x is not None]
        peak = max(observed)
        a, b = total(0, 7), total(7, 7)
        assert row[7:15] == (
            pct(1, 1),
            pct(7, 7),
            pct(30, 30),
            pct(30, 364),
            None if a is None or b is None else a - b,
            peak,
            min(end - timedelta(days=i) for i, x in enumerate(series) if x == peak),
            sum(observed) / len(observed),
        )
        groups = defaultdict(list)
        for i, x in enumerate(series):
            day = end - timedelta(days=i)
            for k in [("week", day - timedelta(days=day.weekday())), ("month", day.replace(day=1))]:
                bucket = groups[k]
                if x is not None:
                    bucket.append(x)
        periods = db.execute(sql("agg_topic_period")).fetchall()
        assert len(groups) == len(periods)
        for _, g, d, v, complete in periods:
            vals = groups[g, d]
            assert v == (sum(vals) if vals else None)
            assert complete == (len(vals) == (7 if g == "week" else monthrange(d.year, d.month)[1]))


@settings(deadline=None)
@given(st.lists(st.one_of(st.none(), st.integers(98, 103)), min_size=1, max_size=30))
def test_rankings(values: list[int | None]) -> None:
    with duckdb.connect() as db:
        db.execute(
            """create table dim_topic as select unnest(range(?))::varchar qid,
            unnest(?::int[]) as v,unnest(range(?))%2 category""",
            [len(values), values, len(values)],
        )
        db.execute("""create table fct_topic_daily as select qid,date '2024-01-31'-i::int as date,
            if(i=0,v,100) as views from dim_topic cross join range(14) t(i)""")
        rows = db.execute(sql("agg_topic_stats")).fetchall()
        for col in range(15, 20):
            for category in [0, 1] if col == 16 else [None]:
                ids = [
                    str(i)
                    for i, v in enumerate(values)
                    if v is not None and (category is None or category == i % 2)
                ]
                ids.sort(key=lambda q: ((1 if col == 19 else -1) * values[int(q)], q))
                for row in rows:
                    q = row[0]
                    if category is None or int(q) % 2 == category:
                        assert row[col] == (ids.index(q) + 1 if q in ids else None)
