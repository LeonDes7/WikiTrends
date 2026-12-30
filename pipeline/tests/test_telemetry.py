"""Offline verification of the weekly operational boundary."""

import json
from datetime import timedelta

import pytest
import yaml

from tests.fakes.weekly import Weekly
from tests.test_weekly import NOW, START, Clock, execute
from wikitrends.errors import DataQualityError
from wikitrends.lake.local import LocalLake
from wikitrends.weekly import backfill, telemetry
from wikitrends.weekly.collect import Counts
from wikitrends.weekly.operations import handoff
from wikitrends.weekly.settings import ROOT, store
from wikitrends.weekly.telemetry import LEDGER, Ledger, LedgerEntry, Telemetry, append, summary


def report(root):
    return json.loads(next((root / "ops/runs").glob("*.json")).read_bytes())


def row(i, *, padding=0):
    return LedgerEntry(
        run_id=str(i),
        at=NOW + timedelta(hours=i),
        weeks_published=1,
        weeks_revised=0,
        weeks_withheld=0,
        records_published=12,
        stored_days=7,
        expected_days=7,
        requests=8,
        retries=0,
        missing_dates=[],
        recovered_dates=[],
        warnings=["x" * padding],
        blocking_checks={"weekly_gate": "pass"},
        stage_seconds={"collect": 1.0},
    )


def test_ledger_window_and_upsert():
    newest = row(52 * 7 * 24)
    body = append(append(append(None, row(0)), row(1)), newest)
    assert [r.run_id for r in Ledger.model_validate_json(body).runs] == ["1", newest.run_id]
    assert append(body, newest) == body


@pytest.mark.parametrize("padding", [0, 2000])
def test_count_and_size(padding):
    old = Ledger(schema_version=1, runs=[row(i, padding=padding) for i in reversed(range(205))])
    body = append(old.model_dump_json().encode(), row(205, padding=padding))
    runs = Ledger.model_validate_json(body).runs
    assert len(body) <= 262144
    assert len(runs) < 200 if padding else len(runs) == 200
    assert [int(r.run_id) for r in runs] == list(range(206 - len(runs), 206))


def test_timing_and_checks():
    clock = Clock()
    stats = Telemetry(clock)
    with stats.stage("collect"):
        clock.sleep(3)
    with pytest.raises(DataQualityError), stats.stage("quality", "staging_verify"):
        clock.sleep(2)
        raise DataQualityError("invalid")
    assert stats.stages == {"collect": 3, "quality": 2}
    assert stats.checks == {"staging_verify": "fail"}


def test_pacing_backoffs_count_observed_waits_only():
    counts = Counts()
    counts.observe_wait(1)
    counts.response(429)
    counts.observe_wait(0)
    assert counts.rate_limit_backoffs == 0
    counts.observe_wait(3)
    counts.observe_wait(1)
    counts.response(429)
    counts.response(200)
    counts.observe_wait(1)
    assert counts.rate_limit_backoffs == 1


def test_counters_repair_noop(tmp_path):
    destination = store(tmp_path / "remote")
    fake = Weekly()
    gap = str(START)
    fake.responses = {gap: [404] * 3, str(START + timedelta(days=1)): [429, 503], "action": [503]}
    first = tmp_path / "first"
    execute(first, fake, "weekly", destination=destination)
    data = report(first)
    assert data["publication_status"] == "published"
    assert data["schema_version"] == 1
    assert data["requests"] == data["top_requests"] + data["resolution_requests"]
    assert data["top_retries"] == 4 and data["resolution_retries"] == 1
    assert data["http_429"] == data["rate_limit_retries"] == data["retry_recoveries"] == 1
    assert data["http_5xx"] == 2
    assert data["quality"]["blocking_checks"]["weekly_gate"] == "pass"
    assert "incomplete_week" in data["quality"]["warnings"]
    assert data["coverage"] == {"expected_days": 7, "stored_days": 6, "missing_dates": [gap]}
    assert data["reuse"] is None
    assert {"restore", "collect", "clean_rank", "quality", "publish", "telemetry_export"} <= data[
        "stage_seconds"
    ].keys()
    second = tmp_path / "second"
    execute(second, fake, "weekly", destination=destination, scheduled=True)
    repaired = report(second)
    assert repaired["weeks_revised"] == 1 and repaired["recovered_dates"] == [gap]
    assert repaired["reuse"]["data_files_reused"] >= 6
    latest = destination.latest_valid()
    lake = LocalLake(tmp_path / "check")
    destination.restore(lake)
    assert len(Ledger.model_validate_json(lake.read_bytes(LEDGER)).runs) == 2
    third = tmp_path / "third"
    execute(third, fake, "weekly", destination=destination, scheduled=True)
    assert report(third)["publication_status"] == "no_change"
    assert destination.latest_valid() == latest
    assert handoff(third, 0, "unused") == {}


def fail(*args, **kwargs):
    raise OSError("injected")


@pytest.mark.parametrize("fault", ["serialize", "write", "ledger", "summary"])
def test_reporting_failure(fault, tmp_path, monkeypatch, caplog):
    sha = "b" * 40
    monkeypatch.setenv("GITHUB_SHA", sha)
    if fault == "serialize":
        monkeypatch.setattr(backfill.Session, "report", fail)
    elif fault == "write":
        original = backfill.atomic_write_bytes

        def selective(path, body):
            if path.parent.name == "runs":
                fail()
            original(path, body)

        monkeypatch.setattr(backfill, "atomic_write_bytes", selective)
    elif fault == "ledger":
        monkeypatch.setattr(telemetry, "append", fail)
    execute(tmp_path, Weekly(), "weekly", scheduled=True)
    if fault == "summary":
        with pytest.raises(OSError):
            summary(tmp_path, tmp_path)
    assert "weekly_warning" in caplog.text
    assert handoff(tmp_path, 1, sha)["snapshot_id"].startswith("v2lake-")


def test_corrupt_and_failed_ledger(tmp_path, monkeypatch):
    source = LocalLake(tmp_path / "source")
    staging = LocalLake(tmp_path / "staging")
    stats = Telemetry(Clock())
    source.write_bytes(LEDGER, b"broken")
    stats.stage_ledger(source, staging, lambda: row(1))
    assert source.read_bytes(LEDGER) == b"broken" and not staging.exists(LEDGER)
    assert "ledger_unavailable" in stats.warnings
    prior = append(None, row(0))
    source.write_bytes(LEDGER, prior)
    monkeypatch.setattr(staging, "write_bytes", fail)
    stats.stage_ledger(source, staging, lambda: row(1))
    assert source.read_bytes(LEDGER) == prior and not staging.exists(LEDGER)


@pytest.mark.parametrize("field", ["run_id", "snapshot_id", "git_sha", "reason", "weeks_published"])
def test_critical_identity(field, tmp_path):
    sid = "20250101T000000Z-abcdef"
    data = {
        "run_id": sid,
        "snapshot_id": sid,
        "git_sha": "abc",
        "reason": "complete",
        "weeks_published": 1,
    }
    path = tmp_path / "ops/handoff" / (sid + ".json")
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(data))
    (tmp_path / "latest").write_text(sid)
    assert handoff(tmp_path, 1, "abc")["source_run"] == sid
    data[field] = "20250101T000000Z-abcdea"
    path.write_text(json.dumps(data))
    with pytest.raises(DataQualityError):
        handoff(tmp_path, 1, "abc")


def test_gate_failure_preserved(tmp_path, monkeypatch):
    def reject(*args):
        raise DataQualityError("blocking")

    monkeypatch.setattr(backfill, "gate", reject)
    with pytest.raises(DataQualityError, match="blocking"):
        execute(tmp_path, Weekly(), "weekly")
    record = report(tmp_path)
    assert record["publication_status"] == "failed"
    assert record["quality"]["blocking_checks"]["weekly_gate"] == "fail"
    assert store(tmp_path).latest_valid() is None


def test_failed_verification_survives_broken_report(tmp_path, monkeypatch, caplog):
    target = store(tmp_path / "remote")
    execute(tmp_path / "first", Weekly(), "weekly", destination=target)
    previous = target.latest_valid()

    def reject(lake):
        raise DataQualityError("restore failed")

    monkeypatch.setattr(backfill, "verify", reject)
    monkeypatch.setattr(backfill.Session, "metrics", fail)
    with pytest.raises(DataQualityError, match="restore failed"):
        execute(tmp_path / "second", Weekly(), "weekly", destination=target)
    assert "telemetry_export_failed" in caplog.text
    assert target.latest_valid() == previous
    assert not (tmp_path / "second/ops/handoff").exists()


def test_summary_limit(tmp_path):
    path = tmp_path / "ops/runs/run.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"large": "x" * 70000}))
    out = tmp_path / "summary"
    summary(tmp_path, out)
    assert out.stat().st_size <= 65536 and "truncated" in out.read_text()


def test_only_legacy_callers_can_read_old_records(tmp_path):
    sid = "20250101T000000Z-abcdef"
    path = tmp_path / "ops/runs" / (sid + ".json")
    path.parent.mkdir(parents=True)
    record = {
        "run_id": sid,
        "snapshot_id": sid,
        "git_sha": "abc",
        "reason": "complete",
        "weeks_published": 1,
    }
    path.write_text(json.dumps(record))
    (tmp_path / "latest").write_text(sid)
    assert handoff(tmp_path, 1, "abc")["source_run"] == sid
    with pytest.raises(DataQualityError):
        handoff(tmp_path, 1, "abc", legacy=False)
    record["publication_status"] = "published"
    path.write_text(json.dumps(record))
    with pytest.raises(DataQualityError):
        handoff(tmp_path, 1, "abc")


def test_optional_steps():
    jobs = yaml.safe_load((ROOT / ".github/workflows/v2-weekly.yml").read_bytes())["jobs"]
    for name in ["verify", "publish", "deploy"]:
        assert not jobs[name].get("continue-on-error")
    steps = {s["id"]: s for s in jobs["publish"]["steps"] if "id" in s}
    assert not steps["ingest"].get("continue-on-error")
    for key in ["summary", "telemetry"]:
        assert steps[key]["continue-on-error"] and steps[key]["if"] == "always()"
        assert f"steps.{key}.outcome == 'failure'" in steps["reporting_warning"]["if"]
    assert steps["telemetry"]["with"]["retention-days"] <= 90
    assert "::warning::" in steps["reporting_warning"]["run"]
