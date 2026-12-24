from __future__ import annotations

import json
from pathlib import Path

import pytest

from wikitrends.cli import main
from wikitrends.errors import ExitCode


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A minimal repository layout with a config using local backends inside tmp_path."""
    root = tmp_path / "repo"
    (root / "config").mkdir(parents=True)
    (root / "config" / "pipeline.yaml").write_text(
        "lake:\n  root: .lake\nsnapshots:\n  backend: local\n  local_root: .snapshots\n",
        encoding="utf-8",
    )
    return root


LAST_ERR: list[str] = [""]


def run(capsys: pytest.CaptureFixture[str], repo: Path, *args: str) -> tuple[int, object]:
    """Run the CLI; returns (exit code, parsed stdout). Stderr is kept in LAST_ERR[0]."""
    code = main(["--config", str(repo / "config" / "pipeline.yaml"), *args])
    captured = capsys.readouterr()
    LAST_ERR[0] = captured.err
    out = captured.out
    try:
        return code, json.loads(out) if out.strip() else None
    except json.JSONDecodeError:
        return code, out


def test_help_lists_commands(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--help"]) == 0
    out = capsys.readouterr().out
    for name in ("config", "snapshot", "status", "ingest", "transform", "export"):
        assert name in out


@pytest.mark.parametrize(
    "command", ["ingest", "backfill", "transform", "rebuild", "validate", "export", "run"]
)
def test_placeholders_exit_not_implemented(
    capsys: pytest.CaptureFixture[str], command: str
) -> None:
    assert main([command]) == ExitCode.NOT_IMPLEMENTED
    assert "Spec" in capsys.readouterr().err


def test_config_show_hides_secrets(
    capsys: pytest.CaptureFixture[str], repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GITHUB_TOKEN", "ghs_secret_from_env")
    code, data = run(capsys, repo, "config", "show")
    assert code == 0 and isinstance(data, dict)
    assert data["github_token"] == "set"
    assert "ghs_secret_from_env" not in json.dumps(data)


def test_config_errors_use_config_exit_code(capsys: pytest.CaptureFixture[str], repo: Path) -> None:
    (repo / "config" / "pipeline.yaml").write_text("http:\n  requests_per_minute: 999\n")
    code, _ = run(capsys, repo, "config", "validate")
    assert code == ExitCode.CONFIG
    assert "http.requests_per_minute" in LAST_ERR[0]


def test_validate_require_contact(
    capsys: pytest.CaptureFixture[str], repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    code, _ = run(capsys, repo, "config", "validate", "--require-contact")
    assert code == ExitCode.CONFIG
    monkeypatch.setenv("WIKITRENDS_USER_AGENT__CONTACT", "https://github.com/o/wikitrends")
    code, data = run(capsys, repo, "config", "validate", "--require-contact")
    assert code == 0 and isinstance(data, dict)
    assert "(https://github.com/o/wikitrends)" in data["user_agent"]


def test_snapshot_lifecycle_via_cli(capsys: pytest.CaptureFixture[str], repo: Path) -> None:
    lake = repo / ".lake"
    (lake / "gold").mkdir(parents=True)
    (lake / "gold" / "a.parquet").write_bytes(b"v1")

    code, first = run(capsys, repo, "snapshot", "publish")
    assert code == 0 and isinstance(first, dict) and first["created"]

    (lake / "gold" / "a.parquet").write_bytes(b"v2")
    code, second = run(capsys, repo, "snapshot", "publish")
    assert code == 0 and isinstance(second, dict)
    # The first publish's run record (written on exit) is part of the second snapshot.
    assert second["files_total"] == 2

    code, listed = run(capsys, repo, "snapshot", "list")
    assert code == 0 and isinstance(listed, list) and len(listed) == 2

    code, _ = run(capsys, repo, "snapshot", "rollback", "--to", first["snapshot_id"])
    assert code != 0  # requires --yes
    code, rb = run(capsys, repo, "snapshot", "rollback", "--to", first["snapshot_id"], "--yes")
    assert code == 0 and isinstance(rb, dict) and rb["revoked"] == [second["snapshot_id"]]

    restored = repo / "restored"
    (repo / "config" / "pipeline.yaml").write_text(
        "lake:\n  root: restored\nsnapshots:\n  backend: local\n  local_root: .snapshots\n"
    )
    code, res = run(capsys, repo, "snapshot", "restore")
    assert code == 0 and isinstance(res, dict) and res["snapshot_id"] == first["snapshot_id"]
    assert (restored / "gold" / "a.parquet").read_bytes() == b"v1"

    code, st = run(capsys, repo, "status")
    assert code == 0 and isinstance(st, dict)
    assert st["latest_valid"] == first["snapshot_id"]
    assert st["snapshots"] == {"valid": 1, "revoked": 1}

    code, plan = run(capsys, repo, "snapshot", "prune")
    assert code == 0 and isinstance(plan, dict) and plan["dry_run"] is True


def test_restore_without_snapshots_is_a_storage_error(
    capsys: pytest.CaptureFixture[str], repo: Path
) -> None:
    code, _ = run(capsys, repo, "snapshot", "restore")
    assert code == ExitCode.STORAGE
