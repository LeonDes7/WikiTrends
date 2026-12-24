"""Retention policy and garbage collection: pure planner tests plus an end-to-end prune."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

from hypothesis import given
from hypothesis import strategies as st

from tests.conftest import Clock, StoreFactory
from wikitrends.config import RetentionSettings
from wikitrends.lake.local import LocalLake
from wikitrends.runctx import new_run_id
from wikitrends.snapshots.models import (
    ReleaseInfo,
    SnapshotInfo,
    SnapshotStatus,
    blob_name,
)
from wikitrends.snapshots.retention import plan_gc, plan_keep

NOW = datetime(2026, 12, 24, 12, 0, tzinfo=UTC)
POLICY = RetentionSettings()


def snap(
    created: datetime,
    status: SnapshotStatus = SnapshotStatus.VALID,
    updated: datetime | None = None,
) -> SnapshotInfo:
    sid = new_run_id(created)
    return SnapshotInfo(
        snapshot_id=sid,
        status=status,
        updated_at=updated or created,
        release=ReleaseInfo(id=sid, tag=f"lake-{sid}", draft=status is SnapshotStatus.DRAFT),
    )


def test_min_valid_keeps_newest_even_when_old() -> None:
    old = [snap(NOW - timedelta(days=400 + i)) for i in range(5)]
    plan = plan_keep(old, NOW, RetentionSettings(keep_monthly=0, keep_yearly=False))
    newest3 = {s.snapshot_id for s in sorted(old, key=lambda s: s.snapshot_id)[-3:]}
    assert plan.keep == newest3


def test_daily_window_keeps_all_recent_valid() -> None:
    recent = [snap(NOW - timedelta(days=d, hours=1)) for d in range(14)]
    older = [snap(NOW - timedelta(days=d)) for d in (20, 21)]
    plan = plan_keep(recent + older, NOW, RetentionSettings(keep_monthly=0, keep_yearly=False))
    assert {s.snapshot_id for s in recent} <= plan.keep
    assert not ({s.snapshot_id for s in older} & plan.keep)


def test_monthly_keeps_newest_of_each_recent_month_only() -> None:
    # Two snapshots per month (2nd and 20th) for the 18 months ending December 2026.
    snaps = []
    year, month = 2026, 12
    for _ in range(18):
        snaps.append(snap(datetime(year, month, 2, tzinfo=UTC)))
        snaps.append(snap(datetime(year, month, 20, tzinfo=UTC)))
        month -= 1
        if month == 0:
            year, month = year - 1, 12
    policy = RetentionSettings(keep_daily_days=1, keep_monthly=12, keep_yearly=False, min_valid=1)
    plan = plan_keep(snaps, NOW, policy)
    monthly = {sid for sid, why in plan.reasons.items() if "monthly" in why}
    assert len(monthly) == 12
    for sid in monthly:
        created = next(s.created_at for s in snaps if s.snapshot_id == sid)
        same_month = [
            s
            for s in snaps
            if (s.created_at.year, s.created_at.month) == (created.year, created.month)
        ]
        assert sid == max(s.snapshot_id for s in same_month)


def test_yearly_keeps_newest_per_year() -> None:
    snaps = [snap(datetime(y, m, 1, tzinfo=UTC)) for y in (2023, 2024, 2025) for m in (3, 9)]
    policy = RetentionSettings(keep_daily_days=1, keep_monthly=0, keep_yearly=True, min_valid=1)
    plan = plan_keep(snaps, NOW, policy)
    yearly = {sid for sid, why in plan.reasons.items() if "yearly" in why}
    assert {s.created_at for s in snaps if s.snapshot_id in yearly} == {
        datetime(y, 9, 1, tzinfo=UTC) for y in (2023, 2024, 2025)
    }


def test_drafts_and_revoked_expire_after_stale_days() -> None:
    fresh_draft = snap(NOW - timedelta(days=2), SnapshotStatus.DRAFT)
    stale_draft = snap(NOW - timedelta(days=30), SnapshotStatus.DRAFT)
    revoked_recently = snap(
        NOW - timedelta(days=60), SnapshotStatus.REVOKED, updated=NOW - timedelta(days=1)
    )
    plan = plan_keep([fresh_draft, stale_draft, revoked_recently], NOW, POLICY)
    assert fresh_draft.snapshot_id in plan.keep
    assert revoked_recently.snapshot_id in plan.keep
    assert stale_draft.snapshot_id not in plan.keep


def test_gc_keeps_referenced_blobs_and_deletes_the_rest() -> None:
    plan = plan_gc(
        {
            "old": [blob_name("a" * 64), blob_name("b" * 64), "manifest.json"],
            "orphan": [blob_name("c" * 64)],
        },
        referenced={("old", "a" * 64), ("new", "d" * 64)},
    )
    assert plan.delete_releases == {"orphan"}
    assert plan.mark_pruned == {"old"}
    assert plan.delete_assets["old"] == {blob_name("b" * 64), "manifest.json"}


hexes = st.sampled_from([c * 64 for c in "0123456789abcdef"])
sids = st.sampled_from(["s1", "s2", "s3", "s4"])


@given(
    assets=st.dictionaries(sids, st.sets(hexes, max_size=6), max_size=4),
    referenced=st.sets(st.tuples(sids, hexes), max_size=12),
)
def test_gc_never_deletes_a_referenced_blob(
    assets: dict[str, set[str]], referenced: set[tuple[str, str]]
) -> None:
    named = {sid: {blob_name(h) for h in hs} for sid, hs in assets.items()}
    plan = plan_gc(named, referenced)
    for sid, sha in referenced:
        if sid in named and blob_name(sha) in named[sid]:
            assert sid not in plan.delete_releases
            assert blob_name(sha) not in plan.delete_assets.get(sid, set())
    for sid in plan.delete_releases:
        assert not any(r_sid == sid and blob_name(h) in named[sid] for r_sid, h in referenced)


def test_prune_end_to_end_keeps_every_retained_snapshot_restorable(
    make_store: StoreFactory, lake: LocalLake, clock: Clock, tmp_path: Path
) -> None:
    store = make_store()
    clock.now = datetime(2026, 1, 1, tzinfo=UTC)
    lake.write_bytes("silver/stable.parquet", b"never changes")  # shared blob in the first release
    for day in range(60):
        lake.write_bytes("gold/daily.parquet", f"day {day}".encode())
        clock.advance(days=1)
        sid = new_run_id(clock())
        store.publish(lake, snapshot_id=sid, run_id=sid, git_sha="x")
    first_id = store.list_snapshots()[0].snapshot_id

    policy = RetentionSettings(keep_daily_days=7, keep_monthly=2, keep_yearly=False, min_valid=3)
    dry = store.prune(policy, dry_run=True)
    assert dry.dry_run and len(store.list_snapshots()) == 60

    result = store.prune(policy, dry_run=False)
    remaining = store.list_snapshots()
    valid = [s for s in remaining if s.status is SnapshotStatus.VALID]
    assert len(valid) == len(result.keep.keep)
    # The first release still holds the shared blob, so it is pruned rather than deleted.
    assert any(s.snapshot_id == first_id and s.status is SnapshotStatus.PRUNED for s in remaining)
    for s in valid:
        target = LocalLake(tmp_path / f"r-{s.snapshot_id}")
        store.restore(target, snapshot_id=s.snapshot_id)
        assert target.read_bytes("silver/stable.parquet") == b"never changes"

    again = store.prune(policy, dry_run=False)  # idempotent
    assert again.gc.delete_releases == frozenset() and not again.gc.delete_assets
