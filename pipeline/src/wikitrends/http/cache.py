"""On-disk cache for responses whose content can never change (fully past date ranges)."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

from wikitrends.lake.local import atomic_write_bytes


@dataclass(frozen=True)
class CachedResponse:
    url: str
    status: int
    body: bytes


class ResponseCache:
    def __init__(self, root: Path) -> None:
        self.root = root

    def _path(self, url: str) -> Path:
        digest = hashlib.sha256(url.encode()).hexdigest()
        return self.root / digest[:2] / f"{digest}.json"

    def get(self, url: str) -> CachedResponse | None:
        path = self._path(url)
        if not path.is_file():
            return None
        try:
            meta = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None  # corrupt entry: treat as a miss; it is overwritten on the next store
        if meta.get("url") != url:
            return None
        return CachedResponse(url=url, status=int(meta["status"]), body=meta["body"].encode())

    def put(self, url: str, status: int, body: bytes) -> None:
        try:
            text = body.decode("utf-8")
        except UnicodeDecodeError:
            return
        payload = {"url": url, "status": status, "body": text}
        atomic_write_bytes(self._path(url), json.dumps(payload).encode())

    def discard(self, url: str) -> None:
        self._path(url).unlink(missing_ok=True)
