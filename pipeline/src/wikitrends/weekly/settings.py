import os
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict

from wikitrends.config import RetentionSettings
from wikitrends.runctx import is_run_id
from wikitrends.snapshots.local_backend import LocalSnapshotBackend
from wikitrends.snapshots.models import ReleaseInfo
from wikitrends.snapshots.store import SnapshotStore

ROOT = Path(__file__).resolve().parents[4]
PROJECT = "en.wikipedia"


class Profile(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    enabled: bool
    tag_prefix: Literal["v2lake-"]
    min_articles_per_day: Literal[900]
    window_weeks: Literal[54]
    raw_retention_weeks: Literal[62]
    top_base_per_week: Literal[7]
    top_retry_per_week: Literal[14]
    resolution_base_per_week: Literal[20]
    resolution_retry_per_week: Literal[10]
    backfill_top_cap: Literal[1134]
    backfill_resolution_cap: Literal[1000]
    completeness_hours: Literal[72]
    min_days_to_publish: Literal[5]
    checkpoint_minutes: Literal[30]
    max_runtime_minutes: Literal[300]
    retention: RetentionSettings


def config(name: str) -> dict[str, object]:
    return dict(yaml.safe_load((ROOT / "config" / name).read_text(encoding="utf8")))


PROFILE = Profile.model_validate(config("v2.yaml")["v2"])


def enabled() -> bool:
    return os.getenv("WIKITRENDS_V2__ENABLED", str(PROFILE.enabled)).lower() in {"1", "true"}


def guard(tag: str) -> str:
    if not tag.startswith(PROFILE.tag_prefix) or not is_run_id(
        tag.removeprefix(PROFILE.tag_prefix)
    ):
        raise ValueError("Invalid V2 tag")
    return tag


class Backend(LocalSnapshotBackend):
    def list_releases(self) -> list[ReleaseInfo]:
        base = self.root / "releases"
        if not base.is_dir():
            return []
        return [
            self._read(p.name)
            for p in sorted(base.glob("v2lake-*"))
            if (p / "release.json").is_file()
        ]

    def _dir(self, tag: str) -> Path:
        return super()._dir(guard(tag))


def store(root: Path) -> SnapshotStore:
    return SnapshotStore(Backend(root / "v2-snapshots"), tag_prefix=PROFILE.tag_prefix)
