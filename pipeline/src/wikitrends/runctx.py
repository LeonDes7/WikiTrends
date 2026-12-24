"""Run identity: run_id and git sha shared by logs, metrics and snapshots."""

from __future__ import annotations

import os
import re
import secrets
import shutil
import subprocess
from datetime import UTC, datetime
from pathlib import Path

RUN_ID_PATTERN = re.compile(r"^\d{8}T\d{6}Z-[0-9a-f]{6}$")


def utcnow() -> datetime:
    return datetime.now(UTC)


def new_run_id(now: datetime | None = None) -> str:
    """Return ``YYYYMMDDTHHMMSSZ-<6 hex>``; sortable by time and safe for tags and paths."""
    ts = (now or utcnow()).astimezone(UTC)
    return f"{ts:%Y%m%dT%H%M%SZ}-{secrets.token_hex(3)}"


def is_run_id(value: str) -> bool:
    return bool(RUN_ID_PATTERN.match(value))


def git_sha(repo_dir: Path | None = None) -> str:
    """Commit sha from CI (``GITHUB_SHA``) or the local checkout, else ``"unknown"``."""
    env_sha = os.environ.get("GITHUB_SHA")
    if env_sha:
        return env_sha
    git = shutil.which("git")
    if git is None:
        return "unknown"
    try:
        out = subprocess.run(  # noqa: S603 - fixed argv, resolved executable
            [git, "rev-parse", "HEAD"],
            cwd=repo_dir,
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return "unknown"
    sha = out.stdout.strip()
    return sha if out.returncode == 0 and sha else "unknown"
