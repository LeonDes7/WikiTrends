"""Local working lake with atomic writes."""

from __future__ import annotations

import contextlib
import hashlib
import os
import shutil
import tempfile
from collections.abc import Iterator
from pathlib import Path

from wikitrends.errors import StorageError
from wikitrends.lake.keys import validate_key, validate_prefix

_CHUNK = 1 << 20
TEMP_SUFFIX = ".partial"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(_CHUNK):
            digest.update(chunk)
    return digest.hexdigest()


def atomic_copy(src: Path, dest: Path) -> None:
    """Copy ``src`` to ``dest`` so that ``dest`` is either absent/old or complete, never partial."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=dest.parent, prefix=f".{dest.name}.", suffix=TEMP_SUFFIX)
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as out, src.open("rb") as inp:
            shutil.copyfileobj(inp, out, _CHUNK)
            out.flush()
            os.fsync(out.fileno())
        tmp.replace(dest)
    except BaseException:
        with contextlib.suppress(FileNotFoundError):
            tmp.unlink()
        raise


def atomic_write_bytes(dest: Path, data: bytes) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=dest.parent, prefix=f".{dest.name}.", suffix=TEMP_SUFFIX)
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
        tmp.replace(dest)
    except BaseException:
        with contextlib.suppress(FileNotFoundError):
            tmp.unlink()
        raise


class LocalLake:
    """A directory of files addressed by validated relative keys."""

    def __init__(self, root: Path) -> None:
        self.root = root.resolve()

    def path(self, key: str) -> Path:
        validate_key(key)
        target = (self.root / key).resolve()
        if not target.is_relative_to(self.root):
            raise StorageError(f"key escapes lake root: {key!r}")
        return target

    def exists(self, key: str) -> bool:
        return self.path(key).is_file()

    def write_bytes(self, key: str, data: bytes) -> Path:
        dest = self.path(key)
        atomic_write_bytes(dest, data)
        return dest

    def write_file(self, key: str, src: Path) -> Path:
        dest = self.path(key)
        atomic_copy(src, dest)
        return dest

    def read_bytes(self, key: str) -> bytes:
        p = self.path(key)
        if not p.is_file():
            raise StorageError(f"no such key: {key}")
        return p.read_bytes()

    def iter_keys(self, prefix: str = "") -> Iterator[str]:
        """Yield keys under ``prefix`` in sorted order, skipping in-progress temp files."""
        validate_prefix(prefix)
        if not self.root.is_dir():
            return
        found: list[str] = []
        for p in self.root.rglob("*"):
            if not p.is_file() or p.name.endswith(TEMP_SUFFIX):
                continue
            key = p.relative_to(self.root).as_posix()
            if key.startswith(prefix):
                found.append(key)
        yield from sorted(found)
