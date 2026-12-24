"""Backend protocol: the release-like primitives a snapshot store needs.

All snapshot logic (dedup, verification, commit, rollback, retention) lives in
:class:`wikitrends.snapshots.store.SnapshotStore`. A backend only moves bytes and metadata, so a
future Cloudflare R2 backend implements these methods over object keys
(``releases/<tag>/release.json``, ``releases/<tag>/assets/<name>``) and nothing else changes.
"""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

from wikitrends.snapshots.models import AssetInfo, ReleaseInfo


class SnapshotBackend(Protocol):
    #: Largest allowed asset in bytes (GitHub: "each file must be under 2 GiB").
    max_asset_bytes: int
    #: Largest number of assets per release (GitHub: 1,000).
    max_assets_per_release: int

    def list_releases(self) -> list[ReleaseInfo]:
        """All releases including drafts."""
        ...

    def get_release_by_tag(self, tag: str) -> ReleaseInfo | None:
        """A published (non-draft) release by tag, or ``None``."""
        ...

    def create_release(self, tag: str, name: str, body: str) -> ReleaseInfo:
        """Create a **draft** release that is never marked as the repository's latest."""
        ...

    def update_release(
        self,
        release: ReleaseInfo,
        *,
        body: str | None = None,
        draft: bool | None = None,
        prerelease: bool | None = None,
    ) -> ReleaseInfo:
        """Change metadata in one call. ``draft=False`` is the snapshot commit point."""
        ...

    def delete_release(self, release: ReleaseInfo) -> None: ...

    def list_assets(self, release: ReleaseInfo) -> list[AssetInfo]: ...

    def upload_asset(self, release: ReleaseInfo, name: str, path: Path) -> AssetInfo: ...

    def download_asset(self, release: ReleaseInfo, name: str, dest: Path) -> None:
        """Write the asset to ``dest`` (caller handles atomic placement and verification)."""
        ...

    def delete_asset(self, release: ReleaseInfo, name: str) -> None: ...
