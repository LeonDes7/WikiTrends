"""Snapshot store: atomic publish, restore, rollback and retention over any backend."""

from __future__ import annotations

import contextlib
import logging
import secrets
import tempfile
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

from pydantic import ValidationError

from wikitrends.config import RetentionSettings
from wikitrends.errors import IntegrityError, SnapshotNotFoundError, StorageError
from wikitrends.lake.keys import validate_key, validate_prefix
from wikitrends.lake.local import TEMP_SUFFIX, LocalLake, sha256_file
from wikitrends.logs import get_logger, log_event
from wikitrends.runctx import is_run_id, new_run_id, utcnow
from wikitrends.snapshots.backend import SnapshotBackend
from wikitrends.snapshots.models import (
    MANIFEST_ASSET,
    FileEntry,
    ReleaseInfo,
    SnapshotInfo,
    SnapshotManifest,
    SnapshotMeta,
    SnapshotStatus,
    blob_name,
    snapshot_created_at,
)
from wikitrends.snapshots.retention import GcPlan, KeepPlan, plan_gc, plan_keep

_log = get_logger("snapshots")


@dataclass(frozen=True)
class PublishResult:
    created: bool
    snapshot_id: str
    parent_id: str | None
    files_total: int
    bytes_total: int
    blobs_uploaded: int
    bytes_uploaded: int
    blobs_reused: int


@dataclass(frozen=True)
class RestoreResult:
    snapshot_id: str
    files_restored: int
    files_skipped: int
    bytes_downloaded: int


@dataclass(frozen=True)
class PruneResult:
    keep: KeepPlan
    gc: GcPlan
    dry_run: bool
    releases_deleted: list[str] = field(default_factory=list)
    assets_deleted: int = 0


class SnapshotStore:
    def __init__(
        self,
        backend: SnapshotBackend,
        *,
        tag_prefix: str = "lake-",
        clock: Callable[[], datetime] = utcnow,
    ) -> None:
        self.backend = backend
        self.tag_prefix = tag_prefix
        self._clock = clock

    # -- naming --------------------------------------------------------------------------
    def tag(self, snapshot_id: str) -> str:
        return f"{self.tag_prefix}{snapshot_id}"

    def _snapshot_id(self, tag: str) -> str | None:
        if not tag.startswith(self.tag_prefix):
            return None
        sid = tag[len(self.tag_prefix) :]
        return sid if is_run_id(sid) else None

    def _meta(self, snapshot_id: str, status: SnapshotStatus) -> str:
        return SnapshotMeta(
            snapshot_id=snapshot_id, status=status, updated_at=self._clock()
        ).render_body()

    # -- listing -------------------------------------------------------------------------
    def list_snapshots(self) -> list[SnapshotInfo]:
        """All snapshots managed by this store, oldest first."""
        out = []
        for release in self.backend.list_releases():
            sid = self._snapshot_id(release.tag)
            meta = SnapshotMeta.parse_body(release.body)
            if sid is None or meta is None or meta.snapshot_id != sid:
                continue  # not ours
            status = SnapshotStatus.DRAFT if release.draft else meta.status
            out.append(
                SnapshotInfo(
                    snapshot_id=sid, status=status, updated_at=meta.updated_at, release=release
                )
            )
        return sorted(out, key=lambda s: s.snapshot_id)

    def latest_valid(self) -> SnapshotInfo | None:
        valid = [s for s in self.list_snapshots() if s.status is SnapshotStatus.VALID]
        return valid[-1] if valid else None

    def get(self, snapshot_id: str) -> SnapshotInfo:
        for s in self.list_snapshots():
            if s.snapshot_id == snapshot_id:
                return s
        raise SnapshotNotFoundError(f"snapshot not found: {snapshot_id}")

    def read_manifest(self, info: SnapshotInfo) -> SnapshotManifest:
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / MANIFEST_ASSET
            self.backend.download_asset(info.release, MANIFEST_ASSET, dest)
            try:
                manifest = SnapshotManifest.model_validate_json(dest.read_bytes())
            except ValidationError as exc:
                raise IntegrityError(
                    f"manifest of {info.snapshot_id} is invalid or unsafe: {exc.error_count()} "
                    f"error(s), first: {exc.errors()[0]['msg']}"
                ) from exc
        if manifest.snapshot_id != info.snapshot_id:
            raise IntegrityError(
                f"manifest of {info.snapshot_id} claims snapshot id {manifest.snapshot_id}"
            )
        return manifest

    # -- publish -------------------------------------------------------------------------
    def next_snapshot_id(self) -> str:
        """A new id that sorts after every existing snapshot (ids order snapshots in time)."""
        candidate = new_run_id(self._clock())
        existing = [s.snapshot_id for s in self.list_snapshots()]
        if existing and candidate <= max(existing):
            bumped = snapshot_created_at(max(existing)) + timedelta(seconds=1)
            candidate = new_run_id(bumped)
        return candidate

    def publish(
        self,
        lake: LocalLake,
        *,
        run_id: str,
        git_sha: str,
        snapshot_id: str | None = None,
        prefixes: Iterable[str] = ("",),
        force: bool = False,
        carry_forward: bool = False,
        delete_paths: Iterable[str] = (),
    ) -> PublishResult:
        """Publish the lake (keys under ``prefixes``) as a new valid snapshot.

        Commit point: the final ``update_release(draft=False, status=valid)``. Any failure before
        it leaves the previous latest valid snapshot untouched and the draft for inspection.
        """
        if snapshot_id is None:
            snapshot_id = self.next_snapshot_id()
        if not is_run_id(snapshot_id):
            raise StorageError(f"invalid snapshot id: {snapshot_id!r}")
        files = self._scan(lake, prefixes)
        deleted = {validate_key(path) for path in delete_paths}
        if deleted and not carry_forward:
            raise StorageError("delete_paths requires carry_forward")
        if not files and not carry_forward:
            raise StorageError("refusing to publish an empty snapshot")

        parent = self.latest_valid()
        if parent is not None and parent.snapshot_id >= snapshot_id:
            raise StorageError(
                f"snapshot id {snapshot_id} is not newer than latest valid {parent.snapshot_id}"
            )
        parent_manifest = self.read_manifest(parent) if parent else None
        stored: dict[str, str] = {}
        if parent_manifest:
            stored = {f.sha256: f.stored_in for f in parent_manifest.files}

        merged = (
            {entry.path: entry for entry in parent_manifest.files if entry.path not in deleted}
            if carry_forward and parent_manifest
            else {}
        )
        merged.update(
            {
                key: FileEntry(
                    path=key, sha256=sha, bytes=size, stored_in=stored.get(sha, snapshot_id)
                )
                for key, (sha, size) in files.items()
            }
        )
        if not merged:
            raise StorageError("refusing to publish an empty snapshot")
        entries = tuple(merged[key] for key in sorted(merged))
        if (
            parent_manifest is not None
            and not force
            and [(f.path, f.sha256) for f in entries]
            == [(f.path, f.sha256) for f in parent_manifest.files]
        ):
            log_event(_log, "snapshot_unchanged", parent=parent_manifest.snapshot_id)
            return PublishResult(
                created=False,
                snapshot_id=parent_manifest.snapshot_id,
                parent_id=parent_manifest.parent_id,
                files_total=len(entries),
                bytes_total=sum(e.bytes for e in entries),
                blobs_uploaded=0,
                bytes_uploaded=0,
                blobs_reused=len({e.sha256 for e in entries}),
            )

        new_blobs: dict[str, tuple[str, int]] = {}  # sha -> (a key with that content, size)
        for e in entries:
            if e.stored_in == snapshot_id:
                new_blobs.setdefault(e.sha256, (e.path, e.bytes))
        self._check_limits(new_blobs)

        manifest = SnapshotManifest(
            snapshot_id=snapshot_id,
            created_at=self._clock(),
            run_id=run_id,
            git_sha=git_sha,
            parent_id=parent.snapshot_id if parent else None,
            files=entries,
        )
        manifest_bytes = manifest.to_json_bytes()

        tag = self.tag(snapshot_id)
        release = self.backend.create_release(
            tag, f"Lake snapshot {snapshot_id}", self._meta(snapshot_id, SnapshotStatus.DRAFT)
        )
        log_event(_log, "snapshot_draft_created", snapshot_id=snapshot_id, new_blobs=len(new_blobs))
        bytes_uploaded = 0
        for sha, (key, size) in sorted(new_blobs.items()):
            src = lake.path(key)
            if sha256_file(src) != sha:
                raise IntegrityError(f"{key} changed while publishing")
            self.backend.upload_asset(release, blob_name(sha), src)
            bytes_uploaded += size
        with tempfile.TemporaryDirectory() as tmp:
            mpath = Path(tmp) / MANIFEST_ASSET
            mpath.write_bytes(manifest_bytes)
            self.backend.upload_asset(release, MANIFEST_ASSET, mpath)

        self._verify_release(release, new_blobs, len(manifest_bytes))

        # Commit point.
        self.backend.update_release(
            release, body=self._meta(snapshot_id, SnapshotStatus.VALID), draft=False
        )
        result = PublishResult(
            created=True,
            snapshot_id=snapshot_id,
            parent_id=manifest.parent_id,
            files_total=len(entries),
            bytes_total=manifest.total_bytes,
            blobs_uploaded=len(new_blobs),
            bytes_uploaded=bytes_uploaded,
            blobs_reused=len({e.sha256 for e in entries}) - len(new_blobs),
        )
        log_event(_log, "snapshot_published", **result.__dict__)
        return result

    def _scan(self, lake: LocalLake, prefixes: Iterable[str]) -> dict[str, tuple[str, int]]:
        files: dict[str, tuple[str, int]] = {}
        for prefix in prefixes:
            validate_prefix(prefix)
            for key in lake.iter_keys(prefix):
                p = lake.path(key)
                files[key] = (sha256_file(p), p.stat().st_size)
        return files

    def _check_limits(self, new_blobs: dict[str, tuple[str, int]]) -> None:
        too_big = [k for k, size in new_blobs.values() if size > self.backend.max_asset_bytes]
        if too_big:
            raise StorageError(
                f"files exceed the backend asset size limit ({self.backend.max_asset_bytes} "
                f"bytes): {too_big[:5]}"
            )
        if len(new_blobs) + 1 > self.backend.max_assets_per_release:
            raise StorageError(
                f"{len(new_blobs) + 1} assets exceed the per-release limit of "
                f"{self.backend.max_assets_per_release}; compact small files before publishing"
            )

    def _verify_release(
        self, release: ReleaseInfo, new_blobs: dict[str, tuple[str, int]], manifest_size: int
    ) -> None:
        expected = {blob_name(sha): size for sha, (_, size) in new_blobs.items()}
        expected[MANIFEST_ASSET] = manifest_size
        actual = {a.name: a for a in self.backend.list_assets(release)}
        problems = []
        for name, size in expected.items():
            asset = actual.get(name)
            if asset is None:
                problems.append(f"missing {name}")
            elif asset.size != size:
                problems.append(f"{name}: size {asset.size} != {size}")
            elif (
                asset.digest
                and name != MANIFEST_ASSET
                and asset.digest != f"sha256:{name.removesuffix('.blob')}"
            ):
                problems.append(f"{name}: digest {asset.digest}")
        extra = set(actual) - set(expected)
        if extra:
            problems.append(f"unexpected assets {sorted(extra)[:5]}")
        if problems:
            raise IntegrityError(f"draft {release.tag} failed verification: {problems[:10]}")

    # -- restore -------------------------------------------------------------------------
    def restore(
        self,
        lake: LocalLake,
        *,
        snapshot_id: str | None = None,
        prefixes: Iterable[str] = ("",),
    ) -> RestoreResult:
        """Download a valid snapshot into ``lake``; every file is hash-verified."""
        info = self.get(snapshot_id) if snapshot_id else self.latest_valid()
        if info is None:
            raise SnapshotNotFoundError("no valid snapshot to restore")
        if info.status is not SnapshotStatus.VALID:
            raise StorageError(f"snapshot {info.snapshot_id} is {info.status.value}, not valid")
        manifest = self.read_manifest(info)
        wanted = list(prefixes)
        for p in wanted:
            validate_prefix(p)
        releases: dict[str, ReleaseInfo] = {}
        restored = skipped = downloaded = 0
        for entry in manifest.files:
            if not any(entry.path.startswith(p) for p in wanted):
                continue
            dest = lake.path(entry.path)  # validates the key again
            if (
                dest.is_file()
                and dest.stat().st_size == entry.bytes
                and sha256_file(dest) == entry.sha256
            ):
                skipped += 1
                continue
            release = releases.get(entry.stored_in)
            if release is None:
                found = self.backend.get_release_by_tag(self.tag(entry.stored_in))
                if found is None:
                    raise SnapshotNotFoundError(
                        f"{entry.path} is stored in missing snapshot {entry.stored_in}"
                    )
                release = releases[entry.stored_in] = found
            self._download_verified(release, entry, dest)
            restored += 1
            downloaded += entry.bytes
        result = RestoreResult(info.snapshot_id, restored, skipped, downloaded)
        log_event(_log, "snapshot_restored", **result.__dict__)
        return result

    def _download_verified(self, release: ReleaseInfo, entry: FileEntry, dest: Path) -> None:
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_name(f".{dest.name}.{secrets.token_hex(4)}{TEMP_SUFFIX}")
        try:
            self.backend.download_asset(release, blob_name(entry.sha256), tmp)
            if tmp.stat().st_size != entry.bytes or sha256_file(tmp) != entry.sha256:
                raise IntegrityError(f"{entry.path}: downloaded content does not match manifest")
            tmp.replace(dest)
        finally:
            with contextlib.suppress(FileNotFoundError):
                tmp.unlink()

    # -- rollback ------------------------------------------------------------------------
    def rollback(self, to_snapshot_id: str) -> list[str]:
        """Make ``to_snapshot_id`` the latest valid snapshot; revoke every newer valid one.

        Each step leaves a consistent state: the target is (re)validated first, then newer
        snapshots are revoked newest-first.
        """
        snaps = self.list_snapshots()
        target = next((s for s in snaps if s.snapshot_id == to_snapshot_id), None)
        if target is None:
            raise SnapshotNotFoundError(f"snapshot not found: {to_snapshot_id}")
        if target.status not in (SnapshotStatus.VALID, SnapshotStatus.REVOKED):
            raise StorageError(f"cannot roll back to a {target.status.value} snapshot")
        if target.status is SnapshotStatus.REVOKED:
            self.read_manifest(target)  # must still be restorable
            self.backend.update_release(
                target.release,
                body=self._meta(target.snapshot_id, SnapshotStatus.VALID),
                prerelease=False,
            )
        revoked = []
        newer = [
            s for s in snaps if s.snapshot_id > to_snapshot_id and s.status is SnapshotStatus.VALID
        ]
        for s in sorted(newer, key=lambda x: x.snapshot_id, reverse=True):
            self.backend.update_release(
                s.release, body=self._meta(s.snapshot_id, SnapshotStatus.REVOKED), prerelease=True
            )
            revoked.append(s.snapshot_id)
        log_event(_log, "snapshot_rollback", target=to_snapshot_id, revoked=revoked)
        return revoked

    # -- retention -----------------------------------------------------------------------
    def prune(self, policy: RetentionSettings, *, dry_run: bool = True) -> PruneResult:
        snaps = self.list_snapshots()
        keep = plan_keep(snaps, self._clock(), policy)
        referenced: set[tuple[str, str]] = set()
        for s in snaps:
            if s.snapshot_id in keep.keep and s.status in (
                SnapshotStatus.VALID,
                SnapshotStatus.REVOKED,
            ):
                referenced |= self.read_manifest(s).blob_refs()
        not_kept = {
            s.snapshot_id: [a.name for a in self.backend.list_assets(s.release)]
            for s in snaps
            if s.snapshot_id not in keep.keep
        }
        gc = plan_gc(not_kept, referenced)
        if dry_run or gc.is_empty:
            return PruneResult(keep=keep, gc=gc, dry_run=dry_run)

        by_id = {s.snapshot_id: s for s in snaps}
        assets_deleted = 0
        for sid in sorted(gc.mark_pruned):
            info = by_id[sid]
            # Mark first so that a crash mid-way never leaves a "valid" snapshot without blobs.
            if info.status is not SnapshotStatus.PRUNED:
                self.backend.update_release(
                    info.release, body=self._meta(sid, SnapshotStatus.PRUNED), prerelease=True
                )
            for name in sorted(gc.delete_assets.get(sid, ())):
                self.backend.delete_asset(info.release, name)
                assets_deleted += 1
        for sid in sorted(gc.delete_releases):
            self.backend.delete_release(by_id[sid].release)
        log_event(
            _log,
            "snapshot_pruned",
            level=logging.INFO,
            deleted=sorted(gc.delete_releases),
            pruned=sorted(gc.mark_pruned),
            assets_deleted=assets_deleted,
        )
        return PruneResult(
            keep=keep,
            gc=gc,
            dry_run=False,
            releases_deleted=sorted(gc.delete_releases),
            assets_deleted=assets_deleted,
        )
