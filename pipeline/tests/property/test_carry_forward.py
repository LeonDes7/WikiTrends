from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from tests.conftest import StoreFactory
from typer.testing import CliRunner

from wikitrends.cli import app
from wikitrends.errors import StorageError
from wikitrends.lake.local import LocalLake
from wikitrends.runctx import new_run_id
from wikitrends.snapshots.local_backend import LocalSnapshotBackend
from wikitrends.snapshots.store import SnapshotStore


def test_partial_restore(make_store: StoreFactory, lake: LocalLake, tmp_path: Path) -> None:
    store = make_store()
    for key in ("ops/a", "bronze/b", "bronze/c"):
        lake.write_bytes(key, key.encode())
    store.publish(lake, run_id=new_run_id(), git_sha="a" * 40)
    partial = LocalLake(tmp_path / "partial")
    store.restore(partial, prefixes=["ops/"])
    assert not partial.exists("bronze/b")
    assert not store.publish(
        partial, run_id=new_run_id(), git_sha="a" * 40, carry_forward=True
    ).created
    with pytest.raises(StorageError, match="requires"):
        store.publish(partial, run_id=new_run_id(), git_sha="a" * 40, delete_paths=["bronze/c"])
    partial.write_bytes("ops/a", b"new")
    result = store.publish(
        partial,
        run_id=new_run_id(),
        git_sha="a" * 40,
        carry_forward=True,
        delete_paths=["bronze/c"],
    )
    assert result.blobs_uploaded == 1
    restored = LocalLake(tmp_path / "restored")
    store.restore(restored)
    assert restored.read_bytes("bronze/b") == b"bronze/b"
    assert restored.read_bytes("ops/a") == b"new"
    assert not restored.exists("bronze/c")
    assert store.publish(partial, run_id=new_run_id(), git_sha="a" * 40).files_total == 1


keys = st.sampled_from(["ops/a", "ops/b", "bronze/c", "bronze/d"])
files = st.dictionaries(keys, st.binary(max_size=8))


@settings(max_examples=100, deadline=None)
@given(files, files, st.sets(keys))
def test_property_16_carry_forward_manifest(
    parent: dict[str, bytes], local: dict[str, bytes], deleted: set[str]
) -> None:
    with TemporaryDirectory() as directory:
        root = Path(directory)
        store = SnapshotStore(LocalSnapshotBackend(root / "backend"))
        original = LocalLake(root / "parent")
        current = LocalLake(root / "local")
        for key, data in parent.items():
            original.write_bytes(key, data)
        if parent:
            store.publish(original, run_id=new_run_id(), git_sha="a" * 40)
        base = store.latest_valid()
        before = {e.path: e for e in store.read_manifest(base).files} if base else {}
        for key, data in local.items():
            current.write_bytes(key, data)
        expected = {k: v for k, v in parent.items() if k not in deleted} | local
        if not expected:
            with pytest.raises(StorageError, match="empty"):
                store.publish(
                    current,
                    run_id=new_run_id(),
                    git_sha="a" * 40,
                    carry_forward=True,
                    delete_paths=deleted,
                )
            return
        result = store.publish(
            current, run_id=new_run_id(), git_sha="a" * 40, carry_forward=True, delete_paths=deleted
        )
        assert result.created == (expected != parent)
        latest = store.latest_valid()
        assert latest
        after = {e.path: e for e in store.read_manifest(latest).files}
        assert after.keys() == expected.keys()
        for key in expected.keys() - local.keys():
            assert after[key] == before[key]
        restored = LocalLake(root / "restored")
        store.restore(restored)
        assert {key: restored.read_bytes(key) for key in restored.iter_keys()} == expected


def test_cli_partial_publish(tmp_path: Path) -> None:
    config = tmp_path / "pipeline.yaml"
    config.write_text("snapshots:\n  backend: local\n", encoding="utf-8")
    runner = CliRunner()
    args = ["--config", str(config), "snapshot", "publish"]
    lake = LocalLake(tmp_path / ".lake")
    lake.write_bytes("bronze/a", b"a")
    lake.write_bytes("bronze/b", b"b")
    first = runner.invoke(app, args)
    assert first.exit_code == 0, first.output
    lake.write_bytes("ops/x", b"x")
    result = runner.invoke(
        app,
        [
            *args,
            "--prefix",
            "ops/",
            "--carry-forward",
            "--delete",
            "bronze/a",
            "--delete",
            "bronze/b",
        ],
    )
    assert result.exit_code == 0, result.output
    store = SnapshotStore(LocalSnapshotBackend(tmp_path / ".snapshots"))
    latest = store.latest_valid()
    assert latest
    assert all(not e.path.startswith("bronze/") for e in store.read_manifest(latest).files)
