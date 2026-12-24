"""Snapshot store behaviour, run against the local backend and the (faked) GitHub backend."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests.conftest import Clock, StoreFactory
from tests.fakes.fake_github import Failure, FakeGitHub
from wikitrends.errors import IntegrityError, SnapshotNotFoundError, StorageError, UpstreamError
from wikitrends.lake.local import LocalLake
from wikitrends.runctx import new_run_id
from wikitrends.snapshots.models import MANIFEST_ASSET, SnapshotStatus, blob_name
from wikitrends.snapshots.store import SnapshotStore

FILES = {
    "silver/pageviews_daily/project=en.wikipedia/month=2024-01/data.parquet": b"jan" * 100,
    "silver/pageviews_daily/project=en.wikipedia/month=2024-02/data.parquet": b"feb" * 100,
    "gold/topic_stats/data.parquet": b"gold-v1",
    "ops/runs/run=20261224T070000Z-aaaaaa.parquet": b"run-record",
}


def fill(lake: LocalLake, files: dict[str, bytes]) -> None:
    for key, data in files.items():
        lake.write_bytes(key, data)


def publish(store: SnapshotStore, lake: LocalLake, clock: Clock, **kw: object):  # type: ignore[no-untyped-def]
    clock.advance(minutes=1)
    sid = new_run_id(clock())
    return store.publish(lake, snapshot_id=sid, run_id=sid, git_sha="abc123", **kw)  # type: ignore[arg-type]


def lake_contents(lake: LocalLake) -> dict[str, bytes]:
    return {k: lake.read_bytes(k) for k in lake.iter_keys()}


def test_first_publish_uploads_everything_and_becomes_latest(
    make_store: StoreFactory, lake: LocalLake, clock: Clock
) -> None:
    store = make_store()
    fill(lake, FILES)
    result = publish(store, lake, clock)
    assert result.created
    assert result.parent_id is None
    assert result.files_total == len(FILES)
    assert result.blobs_uploaded == len(set(FILES.values()))
    latest = store.latest_valid()
    assert latest is not None and latest.snapshot_id == result.snapshot_id
    assert [s.status for s in store.list_snapshots()] == [SnapshotStatus.VALID]


def test_unchanged_lake_does_not_create_a_snapshot(
    make_store: StoreFactory, lake: LocalLake, clock: Clock
) -> None:
    store = make_store()
    fill(lake, FILES)
    first = publish(store, lake, clock)
    again = publish(store, lake, clock)
    assert not again.created
    assert again.snapshot_id == first.snapshot_id
    assert len(store.list_snapshots()) == 1
    forced = publish(store, lake, clock, force=True)
    assert forced.created and forced.blobs_uploaded == 0


def test_incremental_publish_uploads_only_changed_content(
    make_store: StoreFactory, lake: LocalLake, clock: Clock
) -> None:
    store = make_store()
    fill(lake, FILES)
    first = publish(store, lake, clock)
    lake.write_bytes("gold/topic_stats/data.parquet", b"gold-v2")
    second = publish(store, lake, clock)
    assert second.created
    assert second.parent_id == first.snapshot_id
    assert second.blobs_uploaded == 1
    assert second.bytes_uploaded == len(b"gold-v2")
    manifest = store.read_manifest(store.get(second.snapshot_id))
    stored = {f.path: f.stored_in for f in manifest.files}
    assert stored["gold/topic_stats/data.parquet"] == second.snapshot_id
    assert stored["gold/topic_stats/data.parquet"] != stored[next(iter(FILES))]
    assert stored[next(iter(FILES))] == first.snapshot_id


def test_restore_reproduces_the_lake_and_is_incremental(
    make_store: StoreFactory, lake: LocalLake, clock: Clock, tmp_path: Path
) -> None:
    store = make_store()
    fill(lake, FILES)
    publish(store, lake, clock)
    lake.write_bytes("gold/topic_stats/data.parquet", b"gold-v2")
    publish(store, lake, clock)

    target = LocalLake(tmp_path / "restored")
    result = store.restore(target)
    assert lake_contents(target) == lake_contents(lake)
    assert result.files_restored == len(FILES)
    again = store.restore(target)
    assert again.files_restored == 0 and again.files_skipped == len(FILES)


def test_restore_with_prefix_and_specific_snapshot(
    make_store: StoreFactory, lake: LocalLake, clock: Clock, tmp_path: Path
) -> None:
    store = make_store()
    fill(lake, FILES)
    first = publish(store, lake, clock)
    lake.write_bytes("gold/topic_stats/data.parquet", b"gold-v2")
    publish(store, lake, clock)

    target = LocalLake(tmp_path / "restored")
    store.restore(target, snapshot_id=first.snapshot_id, prefixes=["gold/"])
    assert lake_contents(target) == {"gold/topic_stats/data.parquet": b"gold-v1"}


def test_failed_upload_keeps_previous_snapshot_latest(
    make_store: StoreFactory, lake: LocalLake, clock: Clock, tmp_path: Path, fake_github: FakeGitHub
) -> None:
    store = make_store()
    fill(lake, FILES)
    good = publish(store, lake, clock)
    lake.write_bytes("gold/topic_stats/data.parquet", b"gold-v2")

    if make_store.backend_kind == "github":  # type: ignore[attr-defined]
        fake_github.failures.append(Failure("POST", "/assets", 500, times=10))
        expected: type[Exception] = UpstreamError
    else:
        original = store.backend.upload_asset

        def broken(*args: object, **kwargs: object) -> None:
            raise StorageError("disk full")

        store.backend.upload_asset = broken  # type: ignore[method-assign,assignment]
        expected = StorageError
    with pytest.raises(expected):
        publish(store, lake, clock)
    if make_store.backend_kind != "github":  # type: ignore[attr-defined]
        store.backend.upload_asset = original  # type: ignore[method-assign]

    latest = store.latest_valid()
    assert latest is not None and latest.snapshot_id == good.snapshot_id
    statuses = [s.status for s in store.list_snapshots()]
    assert statuses == [SnapshotStatus.VALID, SnapshotStatus.DRAFT]
    restored = LocalLake(tmp_path / "restored")
    store.restore(restored)
    assert restored.read_bytes("gold/topic_stats/data.parquet") == b"gold-v1"


def test_verification_failure_is_not_committed(
    make_store: StoreFactory, lake: LocalLake, clock: Clock, fake_github: FakeGitHub
) -> None:
    store = make_store()
    fill(lake, FILES)
    if make_store.backend_kind == "github":  # type: ignore[attr-defined]
        fake_github.truncate_uploads = True
    else:
        real = store.backend.upload_asset

        def truncating(release, name, path):  # type: ignore[no-untyped-def]
            info = real(release, name, path)
            asset = store.backend.root / "releases" / release.tag / "assets" / name  # type: ignore[attr-defined]
            asset.write_bytes(asset.read_bytes()[:-1])
            return info

        store.backend.upload_asset = truncating  # type: ignore[method-assign]
    with pytest.raises(IntegrityError):
        publish(store, lake, clock)
    assert store.latest_valid() is None
    assert [s.status for s in store.list_snapshots()] == [SnapshotStatus.DRAFT]


def test_tampered_blob_is_rejected_on_restore(
    make_store: StoreFactory, lake: LocalLake, clock: Clock, tmp_path: Path, fake_github: FakeGitHub
) -> None:
    store = make_store()
    fill(lake, {"gold/a.parquet": b"original"})
    result = publish(store, lake, clock)
    sha_name = blob_name(store.read_manifest(store.get(result.snapshot_id)).files[0].sha256)
    if make_store.backend_kind == "github":  # type: ignore[attr-defined]
        for release in fake_github.releases.values():
            for asset in release.assets.values():
                if asset.name == sha_name:
                    asset.content = b"tampered"
    else:
        tag = store.tag(result.snapshot_id)
        (tmp_path / "snapshots" / "releases" / tag / "assets" / sha_name).write_bytes(b"tampered")
    target = LocalLake(tmp_path / "restored")
    with pytest.raises(IntegrityError):
        store.restore(target)
    assert list(target.iter_keys()) == []  # nothing partial left behind
    assert not any((tmp_path / "restored").rglob("*.partial"))


def test_manifest_with_path_traversal_is_rejected(
    make_store: StoreFactory, lake: LocalLake, clock: Clock, tmp_path: Path, fake_github: FakeGitHub
) -> None:
    store = make_store()
    fill(lake, {"gold/a.parquet": b"x"})
    result = publish(store, lake, clock)
    info = store.get(result.snapshot_id)
    manifest = json.loads(store.read_manifest(info).to_json_bytes())
    manifest["files"][0]["path"] = "../../outside.txt"
    evil = json.dumps(manifest).encode()
    if make_store.backend_kind == "github":  # type: ignore[attr-defined]
        for release in fake_github.releases.values():
            for asset in release.assets.values():
                if asset.name == MANIFEST_ASSET:
                    asset.content = evil
    else:
        (
            tmp_path / "snapshots" / "releases" / info.release.tag / "assets" / MANIFEST_ASSET
        ).write_bytes(evil)
    with pytest.raises(IntegrityError, match="invalid or unsafe"):
        store.restore(LocalLake(tmp_path / "restored"))
    assert not (tmp_path / "outside.txt").exists()


def test_rollback_and_roll_forward(
    make_store: StoreFactory, lake: LocalLake, clock: Clock, tmp_path: Path
) -> None:
    store = make_store()
    ids = []
    for version in (b"v1", b"v2", b"v3"):
        lake.write_bytes("gold/a.parquet", version)
        ids.append(publish(store, lake, clock).snapshot_id)

    revoked = store.rollback(ids[0])
    assert revoked == [ids[2], ids[1]]
    latest = store.latest_valid()
    assert latest is not None and latest.snapshot_id == ids[0]
    assert {s.snapshot_id: s.status for s in store.list_snapshots()} == {
        ids[0]: SnapshotStatus.VALID,
        ids[1]: SnapshotStatus.REVOKED,
        ids[2]: SnapshotStatus.REVOKED,
    }
    target = LocalLake(tmp_path / "restored")
    store.restore(target)
    assert target.read_bytes("gold/a.parquet") == b"v1"
    with pytest.raises(StorageError, match="revoked"):
        store.restore(target, snapshot_id=ids[2])

    store.rollback(ids[2])  # roll forward to a revoked snapshot re-validates it
    latest = store.latest_valid()
    assert latest is not None and latest.snapshot_id == ids[2]


def test_publish_after_rollback_uses_rolled_back_parent(
    make_store: StoreFactory, lake: LocalLake, clock: Clock
) -> None:
    store = make_store()
    lake.write_bytes("gold/a.parquet", b"v1")
    first = publish(store, lake, clock)
    lake.write_bytes("gold/a.parquet", b"bad")
    publish(store, lake, clock)
    store.rollback(first.snapshot_id)
    lake.write_bytes("gold/a.parquet", b"v2")
    third = publish(store, lake, clock)
    assert third.parent_id == first.snapshot_id


def test_limits_are_checked_before_anything_is_created(
    make_store: StoreFactory, lake: LocalLake, clock: Clock
) -> None:
    fill(lake, {"a/1": b"12345", "a/2": b"x", "a/3": b"y"})
    too_small = make_store(max_asset_bytes=4)
    with pytest.raises(StorageError, match="size limit"):
        publish(too_small, lake, clock)
    assert too_small.list_snapshots() == []
    too_few = make_store(max_assets_per_release=3)
    with pytest.raises(StorageError, match="per-release limit"):
        publish(too_few, lake, clock)
    assert too_few.list_snapshots() == []


def test_rejects_empty_lake_and_non_increasing_ids(
    make_store: StoreFactory, lake: LocalLake, clock: Clock
) -> None:
    store = make_store()
    with pytest.raises(StorageError, match="empty"):
        publish(store, lake, clock)
    lake.write_bytes("a/b", b"1")
    first = publish(store, lake, clock)
    lake.write_bytes("a/b", b"2")
    with pytest.raises(StorageError, match="not newer"):
        store.publish(lake, snapshot_id=first.snapshot_id, run_id="r", git_sha="x")


def test_missing_snapshot_errors(make_store: StoreFactory, lake: LocalLake) -> None:
    store = make_store()
    with pytest.raises(SnapshotNotFoundError):
        store.restore(lake)
    with pytest.raises(SnapshotNotFoundError):
        store.rollback("20260101T000000Z-abcdef")


def test_foreign_releases_are_ignored(
    make_store: StoreFactory, lake: LocalLake, clock: Clock
) -> None:
    store = make_store()
    store.backend.create_release("v1.0.0", "Software release", "not a snapshot")
    store.backend.create_release("lake-not-an-id", "x", "x")
    lake.write_bytes("a/b", b"1")
    publish(store, lake, clock)
    assert len(store.list_snapshots()) == 1
