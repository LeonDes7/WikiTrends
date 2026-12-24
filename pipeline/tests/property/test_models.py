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
@given(st.lists(st.tuples(st.integers(1, 5), st.integers(1, 5), st.integers(0, 500)), min_size=1))
def test_silver(records: list[tuple[int, int, int]]) -> None:
    with duckdb.connect() as db:
        db.execute(
            """create table raw as select 'A' title, unnest(?) as date,
             unnest(?) requested_at, unnest(?) as views, 'a' run_id""",
            list(map(list, zip(*records, strict=True))),
        )
        query = re.sub("read_parquet.*", "raw", sql("stg_pageviews"))
        result = db.execute(query).fetchall()
        assert sorted((d, t, v) for _, d, v, t, _ in result) == [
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
