"""Validation for lake keys and manifest paths.

A key is a relative POSIX path such as
``silver/pageviews_daily/project=en.wikipedia/month=2024-01/data.parquet``.
Validation protects restores from path traversal through a tampered manifest.
"""

from __future__ import annotations

import re

from wikitrends.errors import InvalidKeyError

MAX_KEY_LENGTH = 512
_SEGMENT = re.compile(r"^[A-Za-z0-9_.=+-]+$")


def validate_key(key: str) -> str:
    """Return ``key`` unchanged if safe, else raise ``InvalidKeyError``.

    Rules: non-empty, at most 512 chars, ``/`` separators only, no leading ``/``, no empty, ``.``
    or ``..`` segments, no drive letters, and segments limited to ``[A-Za-z0-9_.=+-]``.
    """
    if not key or len(key) > MAX_KEY_LENGTH:
        raise InvalidKeyError(f"invalid key length: {key!r}")
    if "\\" in key or key.startswith("/") or ":" in key:
        raise InvalidKeyError(f"key must be a relative POSIX path: {key!r}")
    for segment in key.split("/"):
        if segment in {"", ".", ".."}:
            raise InvalidKeyError(f"key has an empty or relative segment: {key!r}")
        if not _SEGMENT.match(segment):
            raise InvalidKeyError(f"key segment has unsupported characters: {segment!r}")
    return key


def validate_prefix(prefix: str) -> str:
    """Prefixes follow key rules but may be empty or end with ``/``."""
    stripped = prefix.rstrip("/")
    if stripped:
        validate_key(stripped)
    return prefix
