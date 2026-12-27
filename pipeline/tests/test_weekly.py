import gzip
import hashlib
import json
from datetime import UTC, date, datetime, timedelta

import httpx
import pytest

from tests.fakes.weekly import Weekly
from wikitrends.errors import DataQualityError
from wikitrends.lake.local import LocalLake
from wikitrends.weekly.backfill import Session, run
from wikitrends.weekly.collect import Day
from wikitrends.weekly.models import SCHEMAS, Board, Index
from wikitrends.weekly.plan import WEEK, days, window
from wikitrends.weekly.settings import ROOT, store

NOW = datetime(2025, 2, 6, 12, tzinfo=UTC)
START = window(NOW)[-1]


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.t += s


def execute(root, fake, command="publish", **kwargs):
    clock = Clock()
    return run(
        root,
        command,
        now=NOW,
        transport=httpx.MockTransport(fake),
        clock=clock,
        sleep=clock.sleep,
        **kwargs,
    )


def restore(root):
    lake = LocalLake(root / "read")
    store(root).restore(lake)
    return lake


def index(root):
    return Index.model_validate_json(restore(root).read_bytes("export/meta/weeks.json"))


EXPECTED = {
    "leaderboard": "f87ed83c7759957fea577ff91c0fbb3a67318d7d28ffc97f8d4d54a7ba855b8a",
    "week": "2c580b7399302dbaa8233845ff86ecf28d84946db543af6ee986be2e301a07a2",
    "index": "9a4374a5848e6354ad754ff323a2680b39ee6da20ae560d392973aa50a0d82c4",
    "board": "87101459d339f82a33a329457a1ae8e4e0f23d3cc67570cc65991abaf188fbfb",
}


def test_v2_schema_fingerprints() -> None:
    assert SCHEMAS.keys() == EXPECTED.keys()
    for name, model in SCHEMAS.items():
        schema = json.dumps(model.model_json_schema(), sort_keys=True)
        assert hashlib.sha256(schema.encode()).hexdigest() == EXPECTED[name], name


def test_contracts():
    for name, model in SCHEMAS.items():
        assert (
            json.loads((ROOT / f"schemas/v2/{name}.schema.json").read_text())
            == model.model_json_schema()
        )


def test_week(tmp_path):
    f = Weekly()
    dates = list(map(str, days(START)))
    f.responses = {dates[0]: [404], dates[1]: [429, 503], dates[2]: [404] * 3, dates[3]: [0]}
    counts = execute(tmp_path, f, "collect")
    assert (counts.top_requests, counts.top_retries) == (12, 5)
    assert counts.days_rejected == counts.days_missing == 1
    lake = restore(tmp_path)
    record = Day.model_validate_json(
        gzip.decompress(lake.read_bytes(f"bronze/rejected/{dates[3]}.json.gz"))
    )
    assert record.payload == {"items": []}
    assert execute(tmp_path, f, "collect").top_requests == 2
    assert execute(tmp_path, f).records_published == 900
    assert index(tmp_path).weeks[0].revision == 1
    assert execute(tmp_path, f, refresh=True).top_requests == 0
    before = store(tmp_path).latest_valid()
    assert execute(tmp_path, f, refresh=True, revise=True).top_requests == 7
    assert index(tmp_path).weeks[0].revision == 2
    assert store(tmp_path).get(before.snapshot_id) == before


def test_gate_atomic(tmp_path):
    execute(tmp_path, Weekly(), "publish", refresh=True)
    before = store(tmp_path).latest_valid()
    with pytest.raises(DataQualityError, match="volume_anomaly") as error:
        execute(tmp_path, Weekly(899), "publish", refresh=True, revise=True)
    assert error.value.exit_code == 4
    assert store(tmp_path).latest_valid() == before


def test_caps(tmp_path):
    f = Weekly()
    f.responses = {str(d): [404] * 3 for d in days(START)}
    counts = execute(tmp_path, f, "collect")
    assert counts.top_requests == 21 and counts.top_retries == 14
    assert counts.reason == "budget_exhausted"
    assert execute(tmp_path, f).weeks_published == 0
    assert index(tmp_path).withheld_weeks == [START]
    f.responses = {"action": [503] * 40}
    counts = execute(tmp_path, f, refresh=True)
    assert counts.resolution_requests == 28
    lake = restore(tmp_path)
    board = Board.model_validate_json(lake.read_bytes("export/" + index(tmp_path).weeks[0].file))
    assert all("unresolved" in r.flags for r in board.records)


def test_rollback(tmp_path, monkeypatch):
    execute(tmp_path, Weekly(), "collect")
    before = store(tmp_path).latest_valid()
    from wikitrends.weekly.settings import Backend

    def fail(*args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(Backend, "upload_asset", fail)
    with pytest.raises(OSError, match="disk full"):
        execute(tmp_path, Weekly())
    assert store(tmp_path).latest_valid() == before


@pytest.mark.slow
def test_full_backfill_resume(tmp_path, monkeypatch):
    fake = Weekly()
    original = Session.tick

    def crash(self):
        original(self)
        if self.counts.top_requests == 15:
            self.save()
            raise InterruptedError

    with monkeypatch.context() as patch:
        patch.setattr(Session, "tick", crash)
        with pytest.raises(InterruptedError):
            execute(tmp_path, fake, "backfill")
    counts = execute(tmp_path, fake, "backfill")
    assert counts.top_requests == 363
    assert counts.resolution_requests == 0
    assert counts.reason == "complete"
    assert all(fake.calls[str(d)] == 1 for start in window(NOW) for d in days(start))
    assert len(index(tmp_path).weeks) == 54
    assert counts.records_published == 52 * 900
    assert len(list(restore(tmp_path).iter_keys("bronze/top_day/"))) == 378
    assert all(s.release.tag.startswith("v2lake-") for s in store(tmp_path).list_snapshots())


def test_time_limit_and_interval(tmp_path):
    clock = Clock()
    fake = Weekly()
    saves = []

    def delayed(req):
        clock.t += 1800
        saves.append(len(store(tmp_path).list_snapshots()))
        return fake(req)

    result = run(
        tmp_path,
        "backfill",
        now=NOW,
        transport=httpx.MockTransport(delayed),
        clock=clock,
        sleep=clock.sleep,
    )
    assert result.reason == "time_limit"
    assert saves[:3] == [0, 1, 2]
    assert len(store(tmp_path).list_snapshots()) > saves[-1]


def test_incomplete_and_immutable(tmp_path):
    fake = Weekly(10)
    fake.responses = {str(START): [404] * 3}
    result = execute(tmp_path, fake, refresh=True)
    assert result.weeks_published == 1
    assert index(tmp_path).weeks[0].status == "incomplete"
    assert execute(tmp_path, fake, "publish").top_requests == 0


def test_disabled_and_invalid(tmp_path):
    from wikitrends.errors import ConfigError

    with pytest.raises(ConfigError):
        run(tmp_path, "collect")
    for start in [date(2015, 6, 29), START + WEEK, START + timedelta(days=1)]:
        with pytest.raises(ValueError):
            execute(tmp_path, Weekly(), "collect", start=start)


def test_isolated_retention(tmp_path):
    marker = tmp_path / "v2-snapshots/releases/lake-20250101T000000Z-123456/release.json"
    marker.parent.mkdir(parents=True)
    marker.write_bytes(b"unreadable V1 fixture")
    first = START - 62 * WEEK
    execute(tmp_path, Weekly(1), "collect", start=first)
    old = store(tmp_path).latest_valid()
    execute(tmp_path, Weekly(1), "collect")
    old_keys = {e.path for e in store(tmp_path).read_manifest(old).files}
    current = set(restore(tmp_path).iter_keys())
    assert f"bronze/top_day/{first}.json.gz" in old_keys - current
    assert f"silver/v2_observations/{first}.json.gz" in old_keys - current
    assert marker.read_bytes() == b"unreadable V1 fixture"


def test_scheduled_repair_keeps_partial_progress_and_revises_once(tmp_path):
    first, second = map(str, days(START)[:2])
    fake = Weekly()
    fake.responses = {first: [404] * 3, second: [404] * 4}
    execute(tmp_path, fake, refresh=True)
    original = index(tmp_path).weeks[0]
    assert original.status == "incomplete"
    partial = execute(tmp_path, fake, "weekly", scheduled=True)
    assert (partial.top_requests, partial.weeks_published) == (2, 0)
    assert index(tmp_path).weeks == [original]
    fixed = execute(tmp_path, fake, "weekly", scheduled=True)
    assert (fixed.top_requests, fixed.weeks_published) == (1, 1)
    entry = index(tmp_path).weeks[0]
    assert entry.status == "complete" and entry.revision == original.revision + 1
    board = Board.model_validate_json(restore(tmp_path).read_bytes("export/" + entry.file))
    assert board.week.missing_dates == []
    assert board.records[0].observed_days == 7
    assert board.records[0].observed_views == 7000
    assert fake.calls[first] == 4 and fake.calls[second] == 5
    noop = execute(tmp_path, fake, "weekly", scheduled=True)
    assert noop.top_requests == noop.weeks_published == 0


def test_scheduled_repair_and_current_week_share_checkpoint(tmp_path):
    old = START - WEEK
    fake = Weekly()
    fake.responses = {str(old): [404] * 3}
    execute(tmp_path, fake, start=old, refresh=True)
    first = execute(tmp_path, fake, "weekly", scheduled=True)
    assert first.weeks_published == 2
    assert all(w.status == "complete" for w in index(tmp_path).weeks)


def test_scheduled_repair_retries_invalid_and_short_days(tmp_path):
    fake = Weekly()
    fake.responses = {str(START): [404] * 3 + [0]}
    execute(tmp_path, fake, refresh=True)
    for size in (900, 899):
        fake.size = size
        counts = execute(tmp_path, fake, "weekly", scheduled=True)
        assert counts.days_rejected == 1 and counts.weeks_published == 0
        assert index(tmp_path).weeks[0].revision == 1
    assert execute(tmp_path, Weekly(), "weekly", scheduled=True).weeks_published == 1


def test_scheduled_new_week_waits_for_complete_coverage(tmp_path):
    fake = Weekly()
    fake.responses = {str(START): [404] * 3}
    assert execute(tmp_path, fake, "weekly", scheduled=True).weeks_published == 0
    assert not index(tmp_path).weeks
    retry = execute(tmp_path, fake, "weekly", scheduled=True)
    assert (retry.top_requests, retry.weeks_published) == (1, 1)


def test_scheduled_new_week_does_not_pin_short_input(tmp_path):
    execute(tmp_path, Weekly(899), "collect")
    short = execute(tmp_path, Weekly(899), "weekly", scheduled=True)
    assert short.days_rejected == 7 and short.weeks_published == 0
    assert execute(tmp_path, Weekly(), "weekly", scheduled=True).weeks_published == 1


def test_scheduled_rotates_past_persistent_gap(tmp_path):
    old = START - WEEK
    fake = Weekly()
    fake.responses = {str(old): [404] * 9, str(START): [404] * 3}
    for start in [old, START]:
        execute(tmp_path, fake, start=start, refresh=True)
    for _ in range(2):
        result = execute(tmp_path, fake, "weekly", scheduled=True)
        assert result.top_requests == 1
    assert [w.status for w in index(tmp_path).weeks] == ["incomplete", "complete"]
