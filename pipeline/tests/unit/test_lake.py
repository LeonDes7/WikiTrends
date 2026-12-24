from __future__ import annotations

from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from wikitrends.errors import InvalidKeyError, StorageError
from wikitrends.lake.keys import validate_key, validate_prefix
from wikitrends.lake.local import LocalLake

GOOD = [
    "silver/pageviews_daily/project=en.wikipedia/month=2024-01/data.parquet",
    "ops/runs/run=20261224T070000Z-abcdef.parquet",
    "a",
    "a+b/c-d_e.f",
]
BAD = [
    "",
    "/abs",
    "a//b",
    "a/./b",
    "../x",
    "a/../b",
    "a\\b",
    "C:/x",
    "a/b c",
    "a/é",
    "a/",
    "x" * 513,
]


@pytest.mark.parametrize("key", GOOD)
def test_good_keys(key: str) -> None:
    assert validate_key(key) == key


@pytest.mark.parametrize("key", BAD)
def test_bad_keys(key: str) -> None:
    with pytest.raises(InvalidKeyError):
        validate_key(key)


@given(st.text(max_size=60))
def test_accepted_keys_never_escape_the_root(key: str) -> None:
    try:
        validate_key(key)
    except InvalidKeyError:
        return
    parts = key.split("/")
    assert ".." not in parts and not key.startswith("/") and "\\" not in key


def test_prefix_rules() -> None:
    assert validate_prefix("") == ""
    assert validate_prefix("silver/") == "silver/"
    with pytest.raises(InvalidKeyError):
        validate_prefix("../")


def test_write_read_iter(tmp_path: Path) -> None:
    lake = LocalLake(tmp_path)
    lake.write_bytes("b/2", b"two")
    lake.write_bytes("a/1", b"one")
    src = tmp_path / "src.bin"
    src.write_bytes(b"three")
    lake.write_file("b/3", src)
    assert list(lake.iter_keys()) == ["a/1", "b/2", "b/3", "src.bin"]
    assert list(lake.iter_keys("b/")) == ["b/2", "b/3"]
    assert lake.read_bytes("b/3") == b"three"
    assert lake.exists("a/1") and not lake.exists("a/9")
    with pytest.raises(StorageError):
        lake.read_bytes("a/9")


def test_failed_write_leaves_no_partial_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "lake"
    lake = LocalLake(root)
    lake.write_bytes("k", b"old")

    def explode(self: Path, target: Path) -> Path:
        raise OSError("simulated crash before rename")

    monkeypatch.setattr(Path, "replace", explode)
    with pytest.raises(OSError, match="simulated"):
        lake.write_bytes("k", b"new")
    monkeypatch.undo()
    assert lake.read_bytes("k") == b"old"
    assert [p.name for p in root.iterdir()] == ["k"]


def test_iter_keys_skips_temp_files_and_missing_root(tmp_path: Path) -> None:
    assert list(LocalLake(tmp_path / "missing").iter_keys()) == []
    (tmp_path / ".x.abc.partial").write_bytes(b"")
    assert list(LocalLake(tmp_path).iter_keys()) == []
