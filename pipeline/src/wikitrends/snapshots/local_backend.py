"""Directory-backed snapshot backend with GitHub Releases semantics (development and tests).

Layout::

    <root>/releases/<tag>/release.json
    <root>/releases/<tag>/assets/<name>
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
from datetime import UTC, datetime
from pathlib import Path

from wikitrends.errors import SnapshotNotFoundError, StorageError
from wikitrends.lake.local import atomic_copy, atomic_write_bytes, sha256_file
from wikitrends.snapshots.models import AssetInfo, ReleaseInfo

GITHUB_MAX_ASSET_BYTES = 2 * 1024**3 - 1  # "under 2 GiB"
GITHUB_MAX_ASSETS = 1000
_NAME = re.compile(r"^[A-Za-z0-9_.-]+$")


class LocalSnapshotBackend:
    def __init__(
        self,
        root: Path,
        *,
        max_asset_bytes: int = GITHUB_MAX_ASSET_BYTES,
        max_assets_per_release: int = GITHUB_MAX_ASSETS,
    ) -> None:
        self.root = root.resolve()
        self.max_asset_bytes = max_asset_bytes
        self.max_assets_per_release = max_assets_per_release

    # -- helpers ---------------------------------------------------------------------------
    def _dir(self, tag: str) -> Path:
        if not _NAME.match(tag):
            raise StorageError(f"invalid tag: {tag!r}")
        return self.root / "releases" / tag

    def _read(self, tag: str) -> ReleaseInfo:
        path = self._dir(tag) / "release.json"
        if not path.is_file():
            raise SnapshotNotFoundError(f"release not found: {tag}")
        return ReleaseInfo.model_validate_json(path.read_text(encoding="utf-8"))

    def _write(self, release: ReleaseInfo) -> None:
        path = self._dir(release.tag) / "release.json"
        atomic_write_bytes(path, release.model_dump_json(indent=1).encode())

    def _asset_path(self, release: ReleaseInfo, name: str) -> Path:
        if not _NAME.match(name):
            raise StorageError(f"invalid asset name: {name!r}")
        return self._dir(release.tag) / "assets" / name

    # -- protocol --------------------------------------------------------------------------
    def list_releases(self) -> list[ReleaseInfo]:
        base = self.root / "releases"
        if not base.is_dir():
            return []
        return [
            self._read(p.name) for p in sorted(base.iterdir()) if (p / "release.json").is_file()
        ]

    def get_release_by_tag(self, tag: str) -> ReleaseInfo | None:
        try:
            release = self._read(tag)
        except SnapshotNotFoundError:
            return None
        return None if release.draft else release

    def create_release(self, tag: str, name: str, body: str) -> ReleaseInfo:
        if (self._dir(tag) / "release.json").exists():
            raise StorageError(f"release already exists: {tag}")
        release = ReleaseInfo(
            id=tag, tag=tag, draft=True, prerelease=False, body=body, created_at=datetime.now(UTC)
        )
        (self._dir(tag) / "assets").mkdir(parents=True, exist_ok=True)
        self._write(release)
        return release

    def update_release(
        self,
        release: ReleaseInfo,
        *,
        body: str | None = None,
        draft: bool | None = None,
        prerelease: bool | None = None,
    ) -> ReleaseInfo:
        current = self._read(release.tag)
        updated = current.model_copy(
            update={
                k: v
                for k, v in {"body": body, "draft": draft, "prerelease": prerelease}.items()
                if v is not None
            }
        )
        self._write(updated)
        return updated

    def delete_release(self, release: ReleaseInfo) -> None:
        directory = self._dir(release.tag)
        if directory.exists():
            shutil.rmtree(directory)

    def list_assets(self, release: ReleaseInfo) -> list[AssetInfo]:
        directory = self._dir(release.tag) / "assets"
        if not directory.is_dir():
            return []
        out = []
        for p in sorted(directory.iterdir()):
            if p.is_file() and not p.name.startswith("."):
                out.append(
                    AssetInfo(
                        id=p.name,
                        name=p.name,
                        size=p.stat().st_size,
                        digest=f"sha256:{sha256_file(p)}",
                    )
                )
        return out

    def upload_asset(self, release: ReleaseInfo, name: str, path: Path) -> AssetInfo:
        dest = self._asset_path(release, name)
        if dest.exists():
            raise StorageError(f"asset already exists: {release.tag}/{name}")
        atomic_copy(path, dest)
        digest = hashlib.sha256(dest.read_bytes()).hexdigest()
        return AssetInfo(id=name, name=name, size=dest.stat().st_size, digest=f"sha256:{digest}")

    def download_asset(self, release: ReleaseInfo, name: str, dest: Path) -> None:
        src = self._asset_path(release, name)
        if not src.is_file():
            raise SnapshotNotFoundError(f"asset not found: {release.tag}/{name}")
        shutil.copyfile(src, dest)

    def delete_asset(self, release: ReleaseInfo, name: str) -> None:
        self._asset_path(release, name).unlink(missing_ok=True)

    def dump_state(self) -> str:
        """Debug helper: JSON listing of releases and assets."""
        return json.dumps(
            {
                r.tag: {"draft": r.draft, "assets": [a.name for a in self.list_assets(r)]}
                for r in self.list_releases()
            },
            indent=1,
        )
