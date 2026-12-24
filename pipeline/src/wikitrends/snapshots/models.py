"""Snapshot data models: manifest, release/asset descriptors, release-body metadata."""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from enum import StrEnum
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from wikitrends.errors import InvalidKeyError
from wikitrends.lake.keys import validate_key
from wikitrends.runctx import RUN_ID_PATTERN

MANIFEST_ASSET = "manifest.json"
BLOB_SUFFIX = ".blob"
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_META = re.compile(r"<!--\s*wikitrends-meta\s+(\{.*?\})\s*-->", re.S)


def blob_name(sha256: str) -> str:
    return f"{sha256}{BLOB_SUFFIX}"


def snapshot_created_at(snapshot_id: str) -> datetime:
    """Snapshot ids embed their UTC creation time (``YYYYMMDDTHHMMSSZ-xxxxxx``)."""
    return datetime.strptime(snapshot_id[:16], "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)


def _check_snapshot_id(value: str) -> str:
    if not RUN_ID_PATTERN.match(value):
        raise ValueError(f"invalid snapshot id: {value!r}")
    return value


class FileEntry(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    path: str
    sha256: str
    bytes: int = Field(ge=0)
    stored_in: str = Field(description="snapshot id of the release that holds the blob")

    @field_validator("path")
    @classmethod
    def _path(cls, v: str) -> str:
        try:
            return validate_key(v)
        except InvalidKeyError as exc:  # pydantic only wraps ValueError/AssertionError
            raise ValueError(str(exc)) from exc

    @field_validator("sha256")
    @classmethod
    def _sha(cls, v: str) -> str:
        if not _SHA256.match(v):
            raise ValueError("sha256 must be 64 lowercase hex characters")
        return v

    @field_validator("stored_in")
    @classmethod
    def _stored_in(cls, v: str) -> str:
        return _check_snapshot_id(v)


class SnapshotManifest(BaseModel):
    """Immutable description of one snapshot. Written last inside the draft release."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = 1
    snapshot_id: str
    created_at: datetime
    run_id: str
    git_sha: str
    parent_id: str | None
    files: tuple[FileEntry, ...]

    @field_validator("snapshot_id")
    @classmethod
    def _sid(cls, v: str) -> str:
        return _check_snapshot_id(v)

    @model_validator(mode="after")
    def _unique_sorted(self) -> Self:
        paths = [f.path for f in self.files]
        if paths != sorted(paths) or len(set(paths)) != len(paths):
            raise ValueError("manifest files must be unique and sorted by path")
        return self

    @property
    def total_bytes(self) -> int:
        return sum(f.bytes for f in self.files)

    def blob_refs(self) -> set[tuple[str, str]]:
        """``(stored_in, sha256)`` pairs this snapshot needs for a full restore."""
        return {(f.stored_in, f.sha256) for f in self.files}

    def own_blobs(self) -> dict[str, int]:
        """Blobs stored in this snapshot's own release: sha256 -> size."""
        return {f.sha256: f.bytes for f in self.files if f.stored_in == self.snapshot_id}

    def to_json_bytes(self) -> bytes:
        return json.dumps(self.model_dump(mode="json"), indent=1, sort_keys=True).encode()


class SnapshotStatus(StrEnum):
    DRAFT = "draft"  # publish not committed (in progress or failed)
    VALID = "valid"  # committed and eligible to be "latest"
    REVOKED = "revoked"  # was valid; withdrawn by a rollback
    PRUNED = "pruned"  # removed by retention; keeps only blobs still referenced


class ReleaseInfo(BaseModel):
    """Backend-neutral view of a release (GitHub release, local directory, future R2 prefix)."""

    model_config = ConfigDict(frozen=True)

    id: str
    tag: str
    draft: bool
    prerelease: bool = False
    body: str = ""
    created_at: datetime | None = None


class AssetInfo(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    name: str
    size: int
    digest: str | None = None  # "sha256:<hex>" when the backend computes one


class SnapshotMeta(BaseModel):
    """Metadata embedded in the release body as an HTML comment."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    snapshot_id: str
    status: SnapshotStatus
    updated_at: datetime  # time of the last status change (drives draft/revoked expiry)

    def render_body(self) -> str:
        meta = json.dumps(self.model_dump(mode="json"), sort_keys=True)
        return (
            f"WikiTrends data lake snapshot `{self.snapshot_id}` ({self.status.value}).\n\n"
            "Machine-managed by the pipeline; see docs/storage-lifecycle.md. "
            "Do not edit or delete manually.\n\n"
            f"<!-- wikitrends-meta {meta} -->\n"
        )

    @classmethod
    def parse_body(cls, body: str | None) -> SnapshotMeta | None:
        if not body:
            return None
        match = _META.search(body)
        if not match:
            return None
        try:
            return cls.model_validate_json(match.group(1))
        except ValueError:
            return None


class SnapshotInfo(BaseModel):
    model_config = ConfigDict(frozen=True)

    snapshot_id: str
    status: SnapshotStatus
    updated_at: datetime
    release: ReleaseInfo

    @property
    def created_at(self) -> datetime:
        return snapshot_created_at(self.snapshot_id)
