from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from wikitrends.runctx import git_sha, is_run_id, new_run_id
from wikitrends.snapshots.models import snapshot_created_at


def test_run_id_format_and_time_roundtrip() -> None:
    now = datetime(2026, 12, 24, 7, 1, 2, tzinfo=UTC)
    rid = new_run_id(now)
    assert is_run_id(rid)
    assert rid.startswith("20261224T070102Z-")
    assert snapshot_created_at(rid) == now


def test_run_ids_are_unique() -> None:
    now = datetime(2026, 1, 1, tzinfo=UTC)
    assert len({new_run_id(now) for _ in range(200)}) > 190


@pytest.mark.parametrize("bad", ["", "20261224T070102Z", "20261224T070102Z-ABCDEF", "x-abcdef"])
def test_invalid_run_ids(bad: str) -> None:
    assert not is_run_id(bad)


def test_git_sha_prefers_ci_variable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GITHUB_SHA", "deadbeef")
    assert git_sha() == "deadbeef"


def test_git_sha_outside_a_repo_is_unknown(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent))
    assert git_sha(tmp_path) == "unknown"
