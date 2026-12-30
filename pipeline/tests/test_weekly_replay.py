"""Restore faults and replay comparisons against isolated local V2 releases."""

import gzip
import hashlib
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from tests.fakes.weekly import Weekly
from tests.test_weekly import START, execute, restore
from tests.test_weekly_properties import board, day
from wikitrends.errors import DataQualityError
from wikitrends.lake.local import LocalLake
from wikitrends.weekly import backfill
from wikitrends.weekly.clean import clean
from wikitrends.weekly.parquet import write_partition
from wikitrends.weekly.plan import WEEK, days
from wikitrends.weekly.publish import write_layers
from wikitrends.weekly.rank import movement, rank
from wikitrends.weekly.settings import store
from wikitrends.weekly.verify import verify

silver = f"silver/v2_observations/{START}"
gold = f"gold/v2_weeks/{START}"


def hashes(lake, *, replay=False):
    result = {}
    for key in lake.iter_keys():
        # Resumed runs have a different operational history. Compare all data layers.
        if replay and key == "ops/telemetry_ledger.json":
            continue
        data = lake.read_bytes(key)
        if replay and key.endswith((".json", ".json.gz")):
            obj = json.loads(gzip.decompress(data) if key.endswith(".gz") else data)
            if isinstance(obj, dict):
                # Only the build metadata varies. Keep source_run_id and all board fields.
                for field in ("published_at", "run_id", "requested_at"):
                    obj.get("week", obj).pop(field, None)
            data = json.dumps(obj, sort_keys=True).encode()
        result[key] = hashlib.sha256(data).hexdigest()
    return result


@pytest.fixture(scope="module")
def snapshot(tmp_path_factory):
    root = tmp_path_factory.mktemp("weekly")
    fake = Weekly(3)
    fake.responses[str(START)] = [404] * 3
    execute(root, fake, refresh=True)
    return store(root)


def assert_rejected(lake, rule):
    before = hashes(lake)
    with pytest.raises(DataQualityError, match=rule) as exc:
        verify(lake)
    assert exc.value.exit_code == 4
    assert hashes(lake) == before


@pytest.mark.parametrize(
    "rule", ["S1", "S2", "S3", "G1", "G2", "G3", "G4", "Silver JSON", "Gold JSON"]
)
def test_corrupt_restore(tmp_path, snapshot, rule):
    lake = LocalLake(tmp_path)
    snapshot.restore(lake)
    _, history = verify(lake)
    assert not any(k.endswith(".parquet") for k in lake.iter_keys("export/"))
    b = history[START]
    if rule.startswith("S"):
        from pydantic import TypeAdapter

        from wikitrends.weekly.clean import Observation

        rows = TypeAdapter(list[Observation]).validate_json(
            gzip.decompress(lake.read_bytes(silver + ".json.gz"))
        )
        if rule == "S1":
            rows.append(rows[0])
        elif rule == "S2":
            rows[0].date -= WEEK
        elif rule == "S3":
            rows[0].exclusion_reason = "listed"
        else:
            rows[0].views += 1
        write_partition(lake.path(silver + ".parquet"), rows, gold=False)
    elif rule == "G4":
        b.week.leaderboard_count += 1
        lake.write_bytes(gold + ".json", b.week.model_dump_json().encode())
    else:
        row = b.records[1]
        if rule == "G1":
            row.article_id = b.records[0].article_id
        elif rule == "G2":
            row.rank = 5
        elif rule == "G3":
            row.movement = "invalid"
        else:
            row.observed_views += 1
        write_partition(lake.path(gold + ".parquet"), b.records, gold=True)
    assert_rejected(lake, rule)


@settings(max_examples=100, deadline=None)
@given(bad=st.one_of(st.integers(-500, 0), st.integers(8, 500)))
def test_bad_day_counts(snapshot, bad):
    with TemporaryDirectory() as tmp:
        lake = LocalLake(Path(tmp))
        snapshot.restore(lake)
        _, history = verify(lake)
        rows = history[START].records
        rows[0].observed_days = bad
        write_partition(lake.path(gold + ".parquet"), rows, gold=True)
        assert_rejected(lake, "G3")


def test_restore_before_trust(snapshot, tmp_path):
    lake = LocalLake(tmp_path / "fault")
    snapshot.restore(lake)
    lake.path(gold + ".parquet").unlink()
    target = store(tmp_path)
    target.publish(lake, run_id="20250101T000000Z-abcdef", git_sha="fixture")
    before = target.latest_valid()
    with pytest.raises(DataQualityError, match="partition set"):
        execute(tmp_path, Weekly())
    assert target.latest_valid() == before


def test_compressed_partitions_and_failed_write(snapshot, tmp_path, monkeypatch):
    from wikitrends.weekly import publish

    lake = LocalLake(tmp_path / "copy")
    snapshot.restore(lake)
    with duckdb.connect() as db:
        for prefix in (silver, gold):
            codecs = db.execute(
                "SELECT DISTINCT compression FROM parquet_metadata(?)",
                [str(lake.path(prefix + ".parquet"))],
            ).fetchall()
            assert codecs == [("ZSTD",)]
    target = store(tmp_path)
    target.publish(lake, run_id="20250101T000000Z-abcdef", git_sha="fixture")
    before = target.latest_valid()

    def fail(*args, **kwargs):
        raise OSError("Parquet write failed")

    monkeypatch.setattr(publish, "write_partition", fail)
    with pytest.raises(OSError, match="Parquet write failed"):
        execute(tmp_path, Weekly(), refresh=True, revise=True)
    assert target.latest_valid() == before


@settings(max_examples=100, deadline=None)
@given(st.lists(st.integers(0, 100000), min_size=7, max_size=7))
def test_replay_hashes(values):
    bronze = [day(d, v) for d, v in zip(days(START), values, strict=True)]
    results = []
    for i in range(2):
        with TemporaryDirectory() as tmp:
            lake = LocalLake(Path(tmp))
            obs = clean(bronze if i == 0 else reversed(bronze))
            b = board()
            b.week.run_id = str(i)
            b.week.published_at = datetime(2025, 2, 7, tzinfo=UTC) + timedelta(hours=i)
            b.records = movement(rank(START, obs), {}, {})
            write_layers(lake, b.week, obs, b)
            lake.write_bytes("export/weeks/fixture.json", b.model_dump_json().encode())
            results.append(hashes(lake, replay=True))
    assert results[0] == results[1]


def test_resumed_backfill_matches(tmp_path, monkeypatch):
    starts = [START - WEEK, START]
    monkeypatch.setattr(backfill, "window", lambda now: starts)
    # Give both builds identical bronze, including the original collection IDs.
    seed = tmp_path / "seed"
    for d in starts:
        execute(seed, Weekly(), "collect", start=d)
    collected = restore(seed)
    bronze = LocalLake(tmp_path / "inputs")
    for key in collected.iter_keys("bronze/"):
        bronze.write_file(key, collected.path(key))
    index_key = "export/meta/weeks.json"
    bronze.write_file(index_key, collected.path(index_key))
    for root in (tmp_path / "full", tmp_path / "resume"):
        store(root).publish(bronze, run_id="20250101T000000Z-abcdef", git_sha="fixture")

    def build(root):
        execute(root, Weekly(), "backfill")
        lake = restore(root)
        verify(lake)
        return hashes(lake, replay=True)

    expected = build(tmp_path / "full")
    original_week = backfill.Session.week

    def stop(self, *args, **kwargs):
        original_week(self, *args, **kwargs)
        self.save()
        raise InterruptedError

    with monkeypatch.context() as patch:
        patch.setattr(backfill.Session, "week", stop)
        with pytest.raises(InterruptedError):
            build(tmp_path / "resume")
    assert build(tmp_path / "resume") == expected
