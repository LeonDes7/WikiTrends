"""Versioned, deduplicated lake snapshots with atomic publish and rollback."""

from __future__ import annotations

from wikitrends.config import Settings, SnapshotBackendKind
from wikitrends.snapshots.backend import SnapshotBackend
from wikitrends.snapshots.local_backend import LocalSnapshotBackend
from wikitrends.snapshots.store import PruneResult, PublishResult, RestoreResult, SnapshotStore


def build_store(settings: Settings) -> SnapshotStore:
    """Create the configured snapshot store."""
    backend: SnapshotBackend
    if settings.snapshots.backend is SnapshotBackendKind.GITHUB_RELEASE:
        from wikitrends.snapshots.github_backend import GitHubReleaseBackend  # noqa: PLC0415

        assert settings.snapshots.github_repo is not None  # noqa: S101 - validated by config
        token = settings.github_token.get_secret_value() if settings.github_token else None
        backend = GitHubReleaseBackend(
            settings.snapshots.github_repo,
            token,
            user_agent=f"WikiTrends-pipeline (https://github.com/{settings.snapshots.github_repo})",
        )
    else:
        backend = LocalSnapshotBackend(settings.snapshot_local_root)
    return SnapshotStore(backend, tag_prefix=settings.snapshots.tag_prefix)


__all__ = [
    "LocalSnapshotBackend",
    "PruneResult",
    "PublishResult",
    "RestoreResult",
    "SnapshotBackend",
    "SnapshotStore",
    "build_store",
]
