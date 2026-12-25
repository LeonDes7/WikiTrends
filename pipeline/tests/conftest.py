"""Shared fixtures. Only explicitly opted-in live tests may contact Wikimedia."""

from __future__ import annotations

import os
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from tests.fakes.fake_github import FakeGitHub
from wikitrends.lake.local import LocalLake
from wikitrends.logs import clear_registered_secrets
from wikitrends.snapshots.github_backend import GitHubReleaseBackend
from wikitrends.snapshots.local_backend import LocalSnapshotBackend
from wikitrends.snapshots.store import SnapshotStore


@pytest.fixture(autouse=True)
def _isolated_env(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> Iterator[None]:
    """Keep WikiTrends settings only for live tests. Always isolate GitHub credentials."""
    live = request.node.get_closest_marker("live") is not None
    for key in list(os.environ):
        if key.startswith("GITHUB_") or (not live and key.startswith("WIKITRENDS_")):
            monkeypatch.delenv(key, raising=False)
    work = tmp_path / "cwd"
    work.mkdir()
    monkeypatch.chdir(work)
    yield
    clear_registered_secrets()


class Clock:
    def __init__(self, start: datetime) -> None:
        self.now = start

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **kwargs: float) -> datetime:
        self.now += timedelta(**kwargs)
        return self.now


@pytest.fixture
def clock() -> Clock:
    return Clock(datetime(2026, 12, 24, 7, 0, 0, tzinfo=UTC))


@pytest.fixture
def lake(tmp_path: Path) -> LocalLake:
    return LocalLake(tmp_path / "lake")


@pytest.fixture
def fake_github() -> FakeGitHub:
    return FakeGitHub()


StoreFactory = Callable[..., SnapshotStore]


@pytest.fixture(params=["local", "github"])
def make_store(
    request: pytest.FixtureRequest, tmp_path: Path, clock: Clock, fake_github: FakeGitHub
) -> StoreFactory:
    """Build a SnapshotStore over each backend so one contract suite covers both."""

    def factory(**limits: int) -> SnapshotStore:
        if request.param == "local":
            backend: LocalSnapshotBackend | GitHubReleaseBackend = LocalSnapshotBackend(
                tmp_path / "snapshots"
            )
        else:
            backend = GitHubReleaseBackend(
                fake_github.repo,
                "ghs_test_token_value",
                user_agent="WikiTrends-tests",
                transport=fake_github.transport(),
                sleep=lambda _s: None,
            )
        for name, value in limits.items():
            setattr(backend, name, value)
        return SnapshotStore(backend, clock=clock)

    factory.backend_kind = request.param  # type: ignore[attr-defined]
    return factory
