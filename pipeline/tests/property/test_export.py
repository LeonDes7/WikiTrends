from datetime import date, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import duckdb
from hypothesis import given, settings
from hypothesis import strategies as st
from tests.property.test_models import sql

from wikitrends.export import contracts as c
from wikitrends.export.writer import render


def read_export(root: Path) -> dict[str, bytes]:
    files = {}
    for file in root.rglob("*.json"):
        key = "topic" if file.parent.name == "topics" else file.stem
        model = c.FILES[key]
        body = file.read_bytes()
        item = model.model_validate_json(body)
        assert item.model_dump_json().encode() == body
        files[file.relative_to(root).as_posix()] = body
    return files


@settings(deadline=None)
@given(st.lists(st.one_of(st.none(), st.integers(0, 10000)), min_size=1, max_size=100))
def test_export_replay(values: list[int | None]) -> None:
    day = date(2024, 2, 29)
    with (
        TemporaryDirectory() as tmp,
        duckdb.connect() as db,
        patch("wikitrends.export.writer.git_sha", return_value="fixture"),
        patch("wikitrends.export.writer.utcnow", return_value=datetime(2024, 3, 1)),
    ):
        db.execute(
            """create table dim_topic as select 'Q1' qid,'a' title,'a' slug,
            'A' as label,'science' category,[]::varchar[] former_titles,
            'https://example.org' wiki_url,?::date-?::int as first_date""",
            [day, len(values) - 1],
        )
        db.execute(
            """create table fct_topic_daily as select 'Q1' qid,
            ?::date-unnest(range(?))::int as date,unnest(?::bigint[]) as views""",
            [day, len(values), values],
        )
        outputs = []
        for i in range(2):
            for model in ["agg_topic_stats", "agg_topic_period"]:
                db.execute(f"create or replace table {model} as " + sql(model))
            root = Path(tmp) / str(i)
            render(db, root, day, "fixture")
            outputs.append(read_export(root))
        assert len(outputs[0]) == 4
        assert outputs[0] == outputs[1]
