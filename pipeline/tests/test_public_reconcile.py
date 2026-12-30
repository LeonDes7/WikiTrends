"""Synthetic end-to-end analytics and public export checks, without network access."""

import json
import shutil
import subprocess
from pathlib import Path

import duckdb
import httpx
import pytest

from tests.fakes.weekly import Weekly
from tests.test_weekly import START, execute
from wikitrends.lake.local import LocalLake
from wikitrends.weekly.plan import WEEK, days
from wikitrends.weekly.public_reconcile import reconcile
from wikitrends.weekly.reference import MEAN
from wikitrends.weekly.settings import ROOT, store


def synthetic(root: Path) -> Path:
    """Two real Parquet weeks with a blocked ID and eligible rows below rank 1000."""
    fake = Weekly()

    def upstream(request):
        response = fake(request)
        if request.url.path.endswith("api.php"):
            return response
        payload = response.json()
        day = payload["items"][0]
        rows = day["articles"]
        rows[0]["article"] = "T574533"
        if day["day"] in {f"{days(d)[-1]:%d}" for d in (START - WEEK, START)}:
            for i in range(1, 131):
                rows[i]["article"] = f"T{2000 + i}"
        return httpx.Response(200, json=payload)

    for d in (START - WEEK, START):
        execute(root, upstream, "weekly", start=d)
    snapshot = root / "v2lake-20000101T000000Z-000000"
    store(root).restore(LocalLake(snapshot))
    return snapshot


def node(code, *args):
    return json.loads(
        subprocess.check_output(  # noqa: S603 - literal test programs only
            [shutil.which("node"), "--input-type=module", "-e", code, *args],
            cwd=ROOT / "web/src/lib",
            timeout=30,
        )
    )


@pytest.fixture(scope="module")
def build(tmp_path_factory):
    snapshot = synthetic(tmp_path_factory.mktemp("snapshot"))
    files = node(
        """
        import {readSnapshot} from "./weeklySnapshot.ts";
        console.log(JSON.stringify([...readSnapshot(process.argv[1]).files]));
    """,
        str(snapshot),
    )
    return snapshot, files


@pytest.fixture
def exported(build, tmp_path):
    snapshot, files = build
    for name, text in files:
        path = tmp_path / name
        path.parent.mkdir(exist_ok=True)
        path.write_text(text, encoding="utf8")
    return snapshot, tmp_path


def test_valid(exported):
    assert reconcile(*exported) == {"weeks": 2, "rows": 2000, "replacements": 2}


@pytest.mark.parametrize(
    ("field", "bad"),
    [
        ("page_id", 574533),
        ("article_id", "Sex.com"),
        ("article_id", "Invalid replacement"),
        ("canonical_title", "Incorrect"),
        ("rank", 999),
        ("rank", 998),
        ("observed_days", 7),
        ("observed_views", 99999),
        ("avg_daily_rank", 2.505),
        ("movement", "new"),
        ("rank_delta", 1000),
    ],
)
def test_corruption(exported, field, bad):
    snapshot, public = exported
    path = public / f"weeks/{START}-r1.json"
    obj = json.loads(path.read_bytes())
    row = obj["records"][-1]
    assert row[field] != bad
    row[field] = bad
    path.write_text(json.dumps(obj))
    with pytest.raises(ValueError, match=field):
        reconcile(snapshot, public)


@pytest.mark.parametrize("fault", ["missing", "orphan", "timestamp", "index"])
def test_files_and_freshness(exported, fault):
    snapshot, public = exported
    path = public / f"weeks/{START}-r1.json"
    if fault == "missing":
        path.unlink()
    elif fault == "orphan":
        path.with_name("extra.json").write_text("{}")
    elif fault == "timestamp":
        board = json.loads(path.read_bytes())
        board["week"]["published_at"] = "2020-01-01T00:00:00Z"
        path.write_text(json.dumps(board))
    else:
        index = public / "meta/weeks.json"
        data = json.loads(index.read_bytes())
        data["latest_week"] = None
        index.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        reconcile(snapshot, public)


def test_rounding_domain():
    # Half integers differ when rounded to integers. Weekly means round to cents.
    javascript = node("console.log(JSON.stringify([0.5,1.5,2.5,3.5].map(Math.round)))")
    with duckdb.connect() as db:
        ties = db.execute("select round_even(i+0.5,0) from range(4) t(i)").fetchall()
        assert [v for (v,) in ties] == [0, 2, 2, 4]
        assert javascript == [1, 2, 3, 4]
        # All possible remainders for one through seven integer daily ranks.
        means = db.execute(f"""
           select n,k,{MEAN} from range(1,8) ns(n),
             lateral range(0,n) ks(k), lateral (
               select 1+if(i<k,1,0) rank_published from range(n) r(i)
             ) group by n,k order by n,k
        """).fetchall()
        assert len(means) == 28
        web = node("""
          import {publicRankings} from './publicRankings.ts';
          function mean(n,k) {
            const dates=Array.from({length:n},(_,i)=>'2025-01-'+(20+i));
            const week={week_start:dates[0],observed_dates:dates};
            const records=[{article_id:'Sex.com',rank:1}];
            const silver=dates.map((date,i)=>({date,title_key:'Candidate',views:1,
                rank_published:i<k?2:1,excluded:false}));
            return publicRankings([{week,records}],()=>silver)[0].board.records[0].avg_daily_rank;
          }
          const out=[];
          for(let n=1;n<=7;n++) for(let k=0;k<n;k++) out.push(mean(n,k));
          console.log(JSON.stringify([...out,mean(8,1)]));
        """)
        assert web[:-1] == [value for _, _, value in means]
        # Only the deliberately invalid eighth observation permits this half-cent tie.
        eighth = db.execute(
            f"select {MEAN} from (select 1+(i=0)::int rank_published from range(8) t(i))"
        ).fetchall()
        assert eighth == [(1.12,)] and web[-1] == 1.13
