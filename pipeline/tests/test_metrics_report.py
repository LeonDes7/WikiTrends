"""Small artificial V2 cache. No repository data, upstream or runner credentials."""

import gzip
import hashlib
import json
from datetime import UTC, date, datetime, timedelta

import pytest
from pydantic import ValidationError

from wikitrends import metrics_report as metrics
from wikitrends.lake.local import LocalLake
from wikitrends.snapshots.models import FileEntry, SnapshotManifest
from wikitrends.weekly.clean import clean
from wikitrends.weekly.collect import Day
from wikitrends.weekly.models import Board, Entry, Index, Leader, Week
from wikitrends.weekly.publish import write_layers

OLD = "20250201T000000Z-aaaaaa"
NEW = "20250202T000000Z-bbbbbb"
START = date(2025, 1, 20)
NOW = datetime(2025, 2, 2, tzinfo=UTC)


def manifest(files, sid=NEW):
    return SnapshotManifest(
        snapshot_id=sid,
        created_at=NOW,
        run_id=sid,
        git_sha="a" * 40,
        parent_id=OLD if sid == NEW else None,
        files=tuple(sorted(files, key=lambda f: f.path)),
    )


def entry(path, data, owner=NEW):
    return FileEntry(
        path=path, bytes=len(data), stored_in=owner, sha256=hashlib.sha256(data).hexdigest()
    )


def day(d):
    key = f"bronze/top_day/{d}.json.gz"
    rows = [{"article": f"T{i}", "views": 10 - i, "rank": i} for i in range(1, 4)]
    item = {
        "project": "en.wikipedia",
        "access": "all-access",
        "year": str(d.year),
        "month": f"{d:%m}",
        "day": f"{d:%d}",
        "articles": rows,
    }
    return Day(
        date=d,
        status="stored",
        http_status=200,
        attempts=1,
        rows=len(rows),
        object_key=key,
        requested_at=NOW,
        run_id=NEW,
        payload={"items": [item]},
    )


@pytest.mark.parametrize(("shared", "expected"), [(0, 0), (1, 25), (2, 100)])
def test_reuse(shared, expected):
    files = [entry("a", b"A", OLD), entry("b", b"BCD", OLD)]
    child = files[:shared] + [entry(f.path, b"X" * f.bytes) for f in files[shared:]]
    cov = metrics.coverage({START: day(START)})
    result = metrics.transition(manifest(files, OLD), manifest(child), cov, cov)
    assert result.reused_bytes_pct == expected
    assert result.reused_files == shared
    assert result.new_blob_bytes + result.reused_bytes == 4


@pytest.mark.parametrize("field", ["path", "sha256", "stored_in"])
def test_reuse_requires_exact_match(field):
    f = entry("a", b"abc", OLD)
    other = f.model_copy(update={field: {"path": "b", "sha256": "a" * 64, "stored_in": NEW}[field]})
    cov = metrics.coverage({START: day(START)})
    result = metrics.transition(manifest([f], OLD), manifest([other]), cov, cov)
    assert result.reused_bytes == result.reused_files == 0


def test_missing_dates_and_expired_days():
    prior = metrics.coverage(
        {START: day(START), START + timedelta(days=4): day(START + timedelta(days=4))}
    )
    later = START + timedelta(days=3)
    after = metrics.coverage({later: day(later)})
    assert prior.coverage_pct == 40
    assert prior.missing_dates == [START + timedelta(days=i) for i in range(1, 4)]
    result = metrics.transition(manifest([], OLD), manifest([entry("a", b"a")]), prior, after)
    assert result.recovered_dates == [later]


@pytest.fixture
def cache(tmp_path):
    lake = LocalLake(tmp_path / "lake")
    daily = [day(START + timedelta(days=i)) for i in range(-7, 7) if i != -2]
    for d in daily:
        lake.write_bytes(d.object_key, gzip.compress(d.model_dump_json().encode(), mtime=0))
    leaders = [
        Leader(
            article_id=f"T{i}",
            canonical_title="Shared" if pid else f"T{i}",
            page_id=pid,
            week_start=START,
            rank=i,
            resolution_status="resolved" if pid else "unresolved",
            observed_days=7,
            observed_views=7 * (10 - i),
            best_daily_rank=i,
            avg_daily_rank=i,
        )
        for i, pid in enumerate([42, 42, None], 1)
    ]
    week = Week(
        week_start=START,
        week_end=START + timedelta(days=6),
        status="complete",
        observed_dates=[d.date for d in daily[-7:]],
        missing_dates=[],
        delayed_dates=[],
        published_at=NOW,
        revision=1,
        leaderboard_count=3,
        run_id=NEW,
        git_sha="a" * 40,
        left_censored=True,
    )
    board = Board(week=week, records=leaders)
    write_layers(lake, week, clean(daily[-7:]), board)
    record = Entry(week_start=START, status="complete", revision=1, file=f"weeks/{START}-r1.json")
    idx = Index(
        window_start=START,
        window_end=week.week_end,
        latest_week=START,
        withheld_weeks=[],
        weeks=[record],
    )
    lake.write_bytes("export/meta/weeks.json", idx.model_dump_json().encode())
    lake.write_bytes("export/" + record.file, board.model_dump_json().encode())
    root = tmp_path / "cache"
    root.mkdir()
    files = []
    for key in lake.iter_keys(""):
        data = lake.read_bytes(key)
        f = entry(key, data)
        files.append(f)
        (root / f.sha256).write_bytes(data)
    (root / (NEW + ".json")).write_bytes(manifest(files).to_json_bytes())
    return root


def cli(cache, stem):
    return [
        "--cache-dir",
        str(cache),
        "--child-release",
        "v2lake-" + NEW,
        "--measurement-date",
        "2025-02-02",
        "--out-json",
        str(stem.with_suffix(".json")),
        "--out-md",
        str(stem.with_suffix(".md")),
    ]


def test_deterministic_cli_and_schema(cache, tmp_path):
    for name in ("one", "two"):
        assert metrics.main(cli(cache, tmp_path / name)) == 0
    for suffix in [".json", ".md"]:
        assert (tmp_path / ("one" + suffix)).read_bytes() == (
            tmp_path / ("two" + suffix)
        ).read_bytes()
    data = json.loads((tmp_path / "one.json").read_bytes())
    report = metrics.Report.model_validate(data)
    assert report.schema_version == 1
    assert report.coverage.raw_observations == 39
    assert report.coverage.raw_calendar_weeks == 2
    assert report.coverage.missing_dates == [START - timedelta(days=2)]
    assert report.layers.gold_rows == 3
    assert report.layers.gold_partitions == 1
    assert report.layers.distinct_page_ids == report.layers.null_page_ids == 1
    assert report.job_evidence is report.junit is report.transition is None
    assert {"transition", "job_evidence", "junit"} <= report.unavailable.keys()
    with pytest.raises(ValidationError):
        metrics.Report.model_validate({**data, "schema_version": 2})


@pytest.mark.parametrize(
    ("bad", "error"), [(b"longer", "Length mismatch"), (b"xyz", "SHA-256 mismatch")]
)
def test_integrity(tmp_path, bad, error):
    f = entry("a", b"abc")
    (tmp_path / f.sha256).write_bytes(bad)
    with pytest.raises(ValueError, match=error):
        metrics.blob(tmp_path, f)


def test_missing_manifest(tmp_path, capsys):
    with pytest.raises(SystemExit) as exc:
        metrics.main(cli(tmp_path / "absent", tmp_path / "out"))
    assert exc.value.code == 2
    assert NEW + ".json" in capsys.readouterr().err
    assert not (tmp_path / "out.json").exists()


def test_optional_inputs(cache, tmp_path):
    xml = tmp_path / "suite.xml"
    xml.write_text("<testsuite><testcase/><testcase><skipped/></testcase></testsuite>")
    jobs = tmp_path / "jobs.json"
    jobs.write_text(json.dumps({"123": {"snapshot": NEW, "target": "preview", "complete": True}}))
    args = [*cli(cache, tmp_path / "out"), "--junit-xml", str(xml), "--job-evidence", str(jobs)]
    assert metrics.main(args) == 0
    data = json.loads((tmp_path / "out.json").read_bytes())
    assert data["junit"]["suite"] == {"cases": 2, "passed": 1}
    assert data["job_evidence"]["requests"] is None
    assert data["job_evidence"]["jobs"]["123"]["complete"]


def test_paired_cli_recovers_missing_day(cache, tmp_path):
    parent = metrics.manifest(cache, "v2lake-" + NEW)
    absent = f"bronze/top_day/{START}.json.gz"
    previous = manifest(
        [f.model_copy(update={"stored_in": OLD}) for f in parent.files if f.path != absent], OLD
    )
    (cache / (OLD + ".json")).write_bytes(previous.to_json_bytes())
    current = manifest([*previous.files, next(f for f in parent.files if f.path == absent)])
    (cache / (NEW + ".json")).write_bytes(current.to_json_bytes())
    args = [*cli(cache, tmp_path / "paired"), "--parent-release", "v2lake-" + OLD]
    assert metrics.main(args) == 0
    report = metrics.Report.model_validate_json((tmp_path / "paired.json").read_bytes())
    assert report.transition.recovered_dates == [START]
    assert report.transition.new_blobs == 1
    assert report.transition.reused_files == len(previous.files)


def test_cli_rejects_corruption_before_output(cache, tmp_path, capsys):
    first = metrics.manifest(cache, "v2lake-" + NEW).files[0]
    (cache / first.sha256).write_bytes(b"x" * first.bytes)
    with pytest.raises(SystemExit) as exc:
        metrics.main(cli(cache, tmp_path / "invalid"))
    assert exc.value.code == 2
    assert "SHA-256 mismatch" in capsys.readouterr().err
    assert not (tmp_path / "invalid.json").exists()
    assert not (tmp_path / "invalid.md").exists()


def test_no_cache_output(cache):
    with pytest.raises(SystemExit) as exc:
        metrics.main(cli(cache, cache / "invalid"))
    assert exc.value.code == 2
    assert not (cache / "invalid.md").exists()
