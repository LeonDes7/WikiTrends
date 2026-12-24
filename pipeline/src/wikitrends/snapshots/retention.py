"""Retention planning and blob garbage collection (pure functions; no I/O).

Two stages:

1. :func:`plan_keep` decides which snapshots the policy keeps.
2. :func:`plan_gc` decides, for every snapshot that is *not* kept, whether its release can be
   deleted outright or must stay as ``pruned`` because a kept snapshot still references blobs it
   stores. It never schedules deletion of a referenced blob.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from wikitrends.config import RetentionSettings
from wikitrends.snapshots.models import (
    MANIFEST_ASSET,
    SnapshotInfo,
    SnapshotStatus,
    blob_name,
)


@dataclass(frozen=True)
class KeepPlan:
    keep: frozenset[str]
    reasons: Mapping[str, tuple[str, ...]]


@dataclass(frozen=True)
class GcPlan:
    delete_releases: frozenset[str] = frozenset()
    #: snapshot id -> asset names to delete; these releases become ``pruned``
    delete_assets: Mapping[str, frozenset[str]] = field(default_factory=dict)
    mark_pruned: frozenset[str] = frozenset()

    @property
    def is_empty(self) -> bool:
        return not (self.delete_releases or self.delete_assets or self.mark_pruned)


def plan_keep(
    snapshots: Iterable[SnapshotInfo], now: datetime, policy: RetentionSettings
) -> KeepPlan:
    snaps = list(snapshots)
    reasons: dict[str, list[str]] = {}

    def keep(sid: str, why: str) -> None:
        reasons.setdefault(sid, []).append(why)

    valid = sorted(
        (s for s in snaps if s.status is SnapshotStatus.VALID),
        key=lambda s: s.snapshot_id,
        reverse=True,
    )
    for s in valid[: policy.min_valid]:
        keep(s.snapshot_id, "min_valid")

    daily_cutoff = now - timedelta(days=policy.keep_daily_days)
    for s in valid:
        if s.created_at >= daily_cutoff:
            keep(s.snapshot_id, "daily")

    if policy.keep_monthly > 0:
        recent_months = _last_months(now, policy.keep_monthly)
        seen_month: set[tuple[int, int]] = set()
        for s in valid:  # newest first
            month = (s.created_at.year, s.created_at.month)
            if month in recent_months and month not in seen_month:
                seen_month.add(month)
                keep(s.snapshot_id, "monthly")

    if policy.keep_yearly:
        seen_year: set[int] = set()
        for s in valid:
            if s.created_at.year not in seen_year:
                seen_year.add(s.created_at.year)
                keep(s.snapshot_id, "yearly")

    stale_cutoff = now - timedelta(days=policy.stale_draft_days)
    for s in snaps:
        if (
            s.status in (SnapshotStatus.DRAFT, SnapshotStatus.REVOKED)
            and s.updated_at > stale_cutoff
        ):
            keep(s.snapshot_id, f"recent_{s.status.value}")

    return KeepPlan(
        keep=frozenset(reasons),
        reasons={k: tuple(v) for k, v in reasons.items()},
    )


def plan_gc(
    not_kept_assets: Mapping[str, Iterable[str]],
    referenced: Iterable[tuple[str, str]],
) -> GcPlan:
    """Plan deletions for snapshots the policy does not keep.

    ``not_kept_assets``: snapshot id -> asset names currently stored in its release.
    ``referenced``: ``(stored_in, sha256)`` pairs needed by kept snapshots.
    """
    needed: dict[str, set[str]] = {}
    for stored_in, sha in referenced:
        needed.setdefault(stored_in, set()).add(blob_name(sha))

    delete_releases: set[str] = set()
    delete_assets: dict[str, frozenset[str]] = {}
    mark_pruned: set[str] = set()
    for sid, assets in not_kept_assets.items():
        present = set(assets)
        keep_here = needed.get(sid, set()) & present
        if not keep_here:
            delete_releases.add(sid)
            continue
        removable = frozenset(present - keep_here)
        if removable:
            delete_assets[sid] = removable
        mark_pruned.add(sid)
    return GcPlan(
        delete_releases=frozenset(delete_releases),
        delete_assets=delete_assets,
        mark_pruned=frozenset(mark_pruned),
    )


def _last_months(now: datetime, count: int) -> set[tuple[int, int]]:
    year, month = now.year, now.month
    months = set()
    for _ in range(count):
        months.add((year, month))
        month -= 1
        if month == 0:
            year, month = year - 1, 12
    return months


__all__ = ["MANIFEST_ASSET", "GcPlan", "KeepPlan", "plan_gc", "plan_keep"]
