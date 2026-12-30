"""Offline Spec 12 restore and operations contracts."""

import hashlib
import json
import sys
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

import httpx
import pytest
import yaml
from hypothesis import given
from hypothesis import strategies as st

from tests.fakes.fake_github import FakeGitHub
from tests.fakes.weekly import Weekly
from tests.test_weekly import execute
from wikitrends.errors import ConfigError, DataQualityError
from wikitrends.snapshots.models import FileEntry, SnapshotManifest
from wikitrends.snapshots.store import SnapshotStore
from wikitrends.weekly.operations import (
    WeeklyReleases,
    freshness,
    handoff,
    main,
    monitor_status,
    validate_context,
)
from wikitrends.weekly.reconcile import reconcile
from wikitrends.weekly.restore import verify_source
from wikitrends.weekly.settings import ROOT, store

SID = "20261225T045839Z-f85fba"
NOW = datetime(2026, 12, 25, tzinfo=UTC)


@given(st.lists(st.binary(max_size=30), min_size=1, max_size=8))
def test_reconciliation(payloads):
    files = tuple(
        FileEntry(
            path=f"ops/{i}", bytes=len(body), sha256=hashlib.sha256(body).hexdigest(), stored_in=SID
        )
        for i, body in enumerate(payloads)
    )
    manifest = SnapshotManifest(
        snapshot_id=SID, created_at=NOW, run_id=SID, git_sha="test", parent_id=None, files=files
    )
    with TemporaryDirectory() as temp:
        root = Path(temp)
        (root / "ops").mkdir()
        for f, body in zip(files, payloads, strict=True):
            (root / f.path).write_bytes(body)
        result = reconcile(root, manifest)
        assert not result["differences"]
        assert result["bytes"] == manifest.total_bytes
        assert result["files"] == len(payloads)
        (root / "ops/0").write_bytes(payloads[0] + b"x")
        (root / "other").write_bytes(b"")
        assert reconcile(root, manifest)["differences"] == [
            {"path": "ops/0", "kind": "size"},
            {"path": "ops/0", "kind": "digest"},
            {"path": "other", "kind": "extra"},
        ]
        (root / "ops/0").unlink()
        assert reconcile(root, manifest)["differences"] == [
            {"path": "ops/0", "kind": "missing"},
            {"path": "other", "kind": "extra"},
        ]


def test_weekly_publishes_to_separate_store_and_monitors_exact_age(tmp_path, monkeypatch):
    monkeypatch.setattr("wikitrends.weekly.backfill.utcnow", lambda: NOW)
    destination = store(tmp_path / "remote")
    fake = Weekly()
    with pytest.raises(DataQualityError):
        freshness(destination, NOW)
    assert monitor_status(destination, NOW)[0] == "monitor_error"
    result = execute(tmp_path / "runner", fake, "weekly", destination=destination)
    assert result.top_requests == 7 and result.weeks_published == 1
    record = json.loads(next((tmp_path / "runner/ops/runs").glob("*.json")).read_bytes())
    assert record["snapshot_id"] == destination.latest_valid().snapshot_id
    tag, stale = freshness(destination, NOW + timedelta(days=8))
    assert "v2lake-" + record["snapshot_id"] in tag and not stale
    assert freshness(destination, NOW + timedelta(days=8, seconds=1))[1]
    assert monitor_status(destination, NOW + timedelta(days=8))[0] == "fresh"
    assert monitor_status(destination, NOW + timedelta(days=9))[0] == "stale_publication"
    assert not execute(tmp_path / "second", fake, "weekly", destination=destination).top_requests
    with pytest.raises(ConfigError):
        execute(
            tmp_path / "blocked", fake, "weekly", destination=SnapshotStore(destination.backend)
        )


def test_remote_checkpoint_is_atomic_and_resumable(monkeypatch, tmp_path):
    monkeypatch.setenv("GITHUB_SHA", "b" * 40)
    github = FakeGitHub()
    with closing(
        WeeklyReleases(github.repo, "fixture", user_agent="fixture", transport=github.transport())
    ) as backend:
        remote = SnapshotStore(backend, tag_prefix="v2lake-")
        fake = Weekly()
        execute(tmp_path / "job1", fake, "weekly", destination=remote)
        previous = remote.latest_valid()
        assert previous.release.tag.startswith("v2lake-")
        assert remote.read_manifest(previous).git_sha == "b" * 40
        values = handoff(tmp_path / "job1", 1, "b" * 40)
        assert values["snapshot_id"] == previous.release.tag
        verify_source(remote, values["snapshot_id"], values["source_run"], "b" * 40)
        with pytest.raises(ValueError, match="scheduled run"):
            verify_source(remote, values["snapshot_id"], SID, "b" * 40)
        with pytest.raises(ValueError, match="scheduled run"):
            verify_source(remote, values["snapshot_id"], values["source_run"], "c" * 40)
        with pytest.raises(DataQualityError):
            handoff(tmp_path / "job1", 1, "c" * 40)
        skipped = execute(tmp_path / "job2", fake, "weekly", destination=remote)
        assert skipped.top_requests == skipped.weeks_published == 0
        assert handoff(tmp_path / "job2", skipped.weeks_published, "b" * 40) == {}
        latest = remote.latest_valid()
        assert latest == previous

        def reject(lake):
            raise DataQualityError("staging failure")

        monkeypatch.setattr("wikitrends.weekly.publish.verify", reject)
        with pytest.raises(DataQualityError, match="staging failure"):
            execute(tmp_path / "job3", fake, "weekly", destination=remote)
        evidence = next((tmp_path / "job3/ops/runs").glob("*.json"))
        quality = json.loads(evidence.read_bytes())["quality"]
        assert quality["blocking_checks"]["staging_verify"] == "fail"
        assert not (tmp_path / "job3/ops/handoff").exists()
        assert remote.latest_valid() == latest
        assert not github.auth_leaks
        assert all(tag.startswith("v2lake-") for tag in github.tags)


def test_release_isolation(monkeypatch):
    monkeypatch.setenv("GITHUB_SHA", "a" * 40)

    def respond(request):
        assert request.method == "POST"
        payload = json.loads(request.content)
        assert payload["target_commitish"] == "a" * 40
        assert payload["tag_name"] == "v2lake-" + SID and payload["draft"]
        return httpx.Response(201, json={"id": 1, **payload})

    with closing(
        WeeklyReleases(
            "test/repo", None, user_agent="fixture", transport=httpx.MockTransport(respond)
        )
    ) as backend:
        with pytest.raises(ValueError):
            backend.create_release("lake-" + SID, "name", "body")
        with pytest.raises(ValueError):
            backend.get_release_by_tag("lake-" + SID)
        release = backend.create_release("v2lake-" + SID, "name", "body")
        with pytest.raises(ConfigError):
            backend.delete_release(release)
        with pytest.raises(ConfigError):
            backend.delete_asset(release, "manifest.json")


@pytest.mark.parametrize("ref", ["refs/heads/main", "refs/heads/v2"])
@pytest.mark.parametrize("event", ["workflow_dispatch", "schedule"])
def test_operation_context(ref, event):
    validate_context(ref, event)


@pytest.mark.parametrize(
    ("ref", "event"),
    [
        ("refs/heads/feature", "workflow_dispatch"),
        ("refs/tags/v2", "schedule"),
        ("refs/heads/main", "pull_request"),
        ("refs/heads/v2", "push"),
        (None, "schedule"),
        ("refs/heads/main", None),
    ],
)
def test_unauthorized_context(ref, event):
    with pytest.raises(ConfigError):
        validate_context(ref, event)


def test_manual_gates(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["operations", "backfill"])
    monkeypatch.setenv("GITHUB_REF", "refs/heads/v2")
    monkeypatch.setenv("GITHUB_EVENT_NAME", "push")
    monkeypatch.setenv("WIKITRENDS_V2__ENABLED", "1")
    with pytest.raises(ConfigError, match="Expected dispatch"):
        main()
    monkeypatch.setenv("GITHUB_EVENT_NAME", "schedule")
    with pytest.raises(ConfigError, match="Backfill requires manual"):
        main()
    monkeypatch.setenv("GITHUB_EVENT_NAME", "workflow_dispatch")
    monkeypatch.setenv("WIKITRENDS_V2__ENABLED", "0")
    with pytest.raises(ConfigError, match="disabled"):
        main()


def test_scheduler_hygiene():
    workflows = ROOT / ".github/workflows"
    heartbeat = yaml.safe_load((workflows / "keepalive.yml").read_text(encoding="utf8"))["jobs"][
        "heartbeat"
    ]
    assert heartbeat["if"] == "github.ref == 'refs/heads/main'"
    script = heartbeat["steps"][0]["run"]
    assert all(k in script for k in ("v2-weekly.yml", "monitor.yml", "days >= 45"))
    assert "git commit" not in script and "git push" not in script
    monitor = (workflows / "monitor.yml").read_text(encoding="utf8")
    assert all(k in monitor for k in ("stale_publication", "monitor_error", "days >= 45"))


def test_workflow_gates():
    schedules = {"v2-weekly.yml": "0 12 * * 1,2,4", "monitor.yml": "0 14 * * *"}
    for file in ("v2-weekly.yml", "monitor.yml", "keepalive.yml", "v2-deploy.yml"):
        workflow = yaml.safe_load((ROOT / ".github/workflows" / file).read_text(encoding="utf8"))
        triggers = workflow[True]
        if file in schedules:
            assert set(triggers) == {"workflow_dispatch", "schedule"}
            assert triggers["schedule"] == [{"cron": schedules[file]}]
        elif file == "v2-deploy.yml":
            assert set(triggers) == {"workflow_dispatch", "workflow_call"}
            assert all(v["required"] for v in triggers["workflow_call"]["inputs"].values())
        else:
            assert set(triggers) == {"workflow_dispatch"}
        assert workflow["permissions"]["contents"] == "read"
        if file == "keepalive.yml":
            continue
        inputs = (workflow[True]["workflow_dispatch"] or {}).get("inputs", {})
        for job in workflow["jobs"].values():
            if "environment" in job or "needs" not in job:
                assert "refs/heads/v2" in job["if"] and "refs/heads/main" in job["if"]
        if file == "v2-deploy.yml":
            deploy = workflow["jobs"]["deploy"]
            assert workflow["concurrency"] == {
                "group": "v2-pages-${{ inputs.target }}",
                "cancel-in-progress": False,
            }
            assert (
                "github.workflow_ref == 'LeonDes7/WikiTrends/"
                ".github/workflows/v2-weekly.yml@refs/heads/main'" in deploy["if"]
            )
            assert "github.event_name == 'schedule'" in deploy["if"]
            assert "vars.WIKITRENDS_V2_AUTO_PUBLISH == '1'" in deploy["if"]
            assert inputs["target"]["default"] == "preview"
            assert inputs["target"]["options"] == ["preview", "production"]
            assert deploy["environment"] == "v2-publish"
            assert (
                "inputs.target == 'production' && github.ref == 'refs/heads/main'" in deploy["if"]
            )
        if file == "v2-weekly.yml":
            call = workflow["jobs"]["deploy"]
            assert call["uses"] == "./.github/workflows/v2-deploy.yml"
            assert call["needs"] == "publish"
            assert "github.event_name == 'schedule'" in call["if"]
            assert "github.ref == 'refs/heads/main'" in call["if"]
            assert "needs.publish.outputs.snapshot_id != ''" in call["if"]
            assert "vars.WIKITRENDS_V2_AUTO_PUBLISH == '1'" in call["if"]
            assert call["with"] == {
                "target": "production",
                "snapshot_id": "${{ needs.publish.outputs.snapshot_id }}",
                "source_run": "${{ needs.publish.outputs.source_run }}",
            }
            assert workflow["jobs"]["alert"]["permissions"] == {"issues": "write"}
            assert inputs["operation"]["default"] == "verify"
            steps = workflow["jobs"]["publish"]["steps"]
            operation = next(
                s["env"]["OPERATION"] for s in steps if "OPERATION" in s.get("env", {})
            )
            assert (
                "github.event_name == 'schedule' && 'weekly' || inputs.operation || 'verify'"
                in operation
            )
            assert "github.event_name == 'schedule'" in workflow["jobs"]["publish"]["if"]
            publish = workflow["jobs"]["publish"]
            assert publish["environment"] == "v2-publish"
            assert "vars.WIKITRENDS_V2__ENABLED" in publish["if"]
            assert workflow["concurrency"]["cancel-in-progress"] is False
