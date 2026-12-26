"""Properties 13-16. All lakes and snapshots here are disposable local fixtures."""

import gzip
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb
from hypothesis import given, settings
from hypothesis import strategies as st

from tests.test_weekly import START
from tests.test_weekly_properties import board, day
from wikitrends.lake.local import LocalLake
from wikitrends.weekly.clean import clean
from wikitrends.weekly.parquet import GOLD, SILVER, write_partition
from wikitrends.weekly.plan import WEEK, days
from wikitrends.weekly.publish import write_layers
from wikitrends.weekly.rank import movement, rank
from wikitrends.weekly.reference import MEAN, reference

examples = settings(max_examples=100, deadline=None)
silver = f"silver/v2_observations/{START}"
gold = f"gold/v2_weeks/{START}"


def generated(values):
    rows = clean([day(d) for d in days(START)])
    return [
        rows[i].model_copy(
            update={
                "title_key": name,
                "rank_published": position,
                "views": views,
                "excluded": name == "-",
                "exclusion_reason": "dash" if name == "-" else None,
            }
        )
        for (i, name), (position, views) in sorted(values.items())
    ]


samples = st.dictionaries(
    st.tuples(st.integers(0, 6), st.sampled_from(["A", "B", "C", "D", "-", "É"])),
    st.tuples(st.integers(1, 10), st.integers(0, 4)),
    max_size=22,
)


@examples
@given(samples)
def test_parquet_json(values):
    observations = generated(values)
    b = board()
    b.records = movement(rank(START, observations), {}, {"A": (12, "Alias")})
    b.week.leaderboard_count = len(b.records)
    with TemporaryDirectory() as tmp, duckdb.connect() as db:
        lake = LocalLake(Path(tmp))
        write_layers(lake, b.week, list(reversed(observations)), b)
        silver_json = json.loads(gzip.decompress(lake.read_bytes(silver + ".json.gz")))
        silver_json.sort(key=lambda r: (r["date"], r["title_key"]))
        for name, cols, expected in [
            (silver, SILVER, silver_json),
            (gold, GOLD, json.loads(b.model_dump_json())["records"]),
        ]:
            data = db.read_parquet(str(lake.path(name + ".parquet")))
            assert data.columns == list(cols)
            assert list(map(str, data.types)) == list(cols.values())
            actual = [
                json.loads(r[0]) for r in data.query("p", "SELECT to_json(p) FROM p").fetchall()
            ]
            assert actual == [{k: r[k] for k in cols} for r in expected]


@examples
@given(
    samples,
    st.lists(
        st.sampled_from(["missing", "empty", "same", "other", "rename", "shared", "unresolved"]),
        max_size=6,
    ),
)
def test_sql_equivalence(values, pattern):
    # Identical daily ranks and totals force the last tie-breaker.
    values.update({(0, "Twin1"): (1, 42), (0, "Twin2"): (1, 42)})
    obs = generated(values)
    ids = {"Twin1": (1, "Current"), "Twin2": (1, "Current"), "A": (2, "A")}
    past = {}
    paths = {}
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "current.parquet"
        write_partition(path, obs, gold=False)
        for n, kind in enumerate(pattern, 1):
            if kind == "missing":
                continue
            d = START - n * WEEK
            b = board(d)
            titles = {
                "same": [("Twin1", 1)],
                "other": [("X", 3)],
                "rename": [("X", 3), ("Former", 1)],
                "shared": [("X", 1), ("Former", 1)],
                "unresolved": [("A", None)],
                "empty": [],
            }[kind]
            b.records = [
                b.records[0].model_copy(
                    update={
                        "rank": i,
                        "article_id": title,
                        "page_id": page_id,
                    }
                )
                for i, (title, page_id) in enumerate(titles, 1)
            ]
            past[d] = b
            paths[d] = Path(tmp) / f"{d}.parquet"
            write_partition(paths[d], b.records, gold=True)
        assert reference(START, path, paths, ids) == movement(rank(START, obs), past, ids)


def test_cutoff_tie(tmp_path):
    obs = generated({(i % 7, f"T{i:04}"): (1, 10) for i in range(1001)})
    path = tmp_path / "boundary.parquet"
    write_partition(path, obs, gold=False)
    result = reference(START, path, {}, {})
    assert len(result) == 1000
    assert result == movement(rank(START, obs), {}, {})


@examples
@given(st.integers(1, 999), st.sampled_from([1, 3, 5, 7]))
def test_exact_halves(base, extra):
    # A denominator of eight exercises half-even rounding outside the seven-day grain.
    ranks = [base] * 7 + [base + extra]
    with duckdb.connect() as db:
        mean = db.execute(
            "SELECT " + MEAN + " FROM unnest(?) t(rank_published)", [ranks]
        ).fetchone()[0]
    assert mean == round(sum(ranks) / len(ranks), 2)
