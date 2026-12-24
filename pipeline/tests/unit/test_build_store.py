from __future__ import annotations

from pathlib import Path

import pytest

from wikitrends.config import load_settings
from wikitrends.snapshots import build_store
from wikitrends.snapshots.github_backend import GitHubReleaseBackend
from wikitrends.snapshots.local_backend import LocalSnapshotBackend


def test_default_is_local_backend(tmp_path: Path) -> None:
    store = build_store(load_settings())
    assert isinstance(store.backend, LocalSnapshotBackend)
    assert store.tag_prefix == "lake-"


def test_github_backend_from_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("WIKITRENDS_SNAPSHOTS__BACKEND", "github_release")
    monkeypatch.setenv("WIKITRENDS_SNAPSHOTS__GITHUB_REPO", "owner/wikitrends")
    monkeypatch.setenv("GITHUB_TOKEN", "ghs_test_value_123")
    store = build_store(load_settings())
    assert isinstance(store.backend, GitHubReleaseBackend)
    assert store.backend.repo == "owner/wikitrends"
