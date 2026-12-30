"""Scheduled and manual V2 release operations. Local weekly commands never select a remote store."""

import argparse
import json
import os
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from wikitrends.errors import ConfigError, DataQualityError
from wikitrends.lake.local import LocalLake
from wikitrends.runctx import is_run_id, utcnow
from wikitrends.snapshots.github_backend import API, GitHubReleaseBackend, _release
from wikitrends.snapshots.models import ReleaseInfo
from wikitrends.snapshots.store import SnapshotStore

from .backfill import run
from .models import Board, Index
from .settings import PROFILE, enabled, guard

MAX_AGE = timedelta(days=8)


class WeeklyReleases(GitHubReleaseBackend):
    """Pin new tags to the dispatched SHA instead of GitHub's default branch."""

    def list_releases(self) -> list[ReleaseInfo]:
        return [item for item in super().list_releases() if item.tag.startswith(PROFILE.tag_prefix)]

    def get_release_by_tag(self, tag: str) -> ReleaseInfo | None:
        return super().get_release_by_tag(guard(tag))

    def create_release(self, tag: str, name: str, body: str) -> ReleaseInfo:
        response = self._request(
            "POST",
            f"{API}/repos/{self.repo}/releases",
            json={
                "tag_name": guard(tag),
                "target_commitish": os.environ["GITHUB_SHA"],
                "name": name,
                "body": body,
                "draft": True,
                "make_latest": "false",
            },
        )
        return _release(response.json())

    def delete_release(self, release: ReleaseInfo) -> None:
        raise ConfigError("Remote release cleanup is disabled")

    def delete_asset(self, release: ReleaseInfo, name: str) -> None:
        raise ConfigError("Remote asset cleanup is disabled")


def freshness(store: SnapshotStore, now: datetime) -> tuple[str, bool]:
    if store.tag_prefix != PROFILE.tag_prefix:
        raise ConfigError("Only V2 snapshots may be monitored")
    latest = store.latest_valid()
    if latest is None:
        raise DataQualityError("No valid V2 snapshot")
    tag = guard(latest.release.tag)
    with TemporaryDirectory() as tmp:
        lake = LocalLake(Path(tmp))
        store.restore(lake, snapshot_id=latest.snapshot_id, prefixes=["export/"])
        index = Index.model_validate_json(lake.read_bytes("export/meta/weeks.json"))
        start = index.latest_week
        if start is None:
            raise DataQualityError("No published week")
        entry = next((e for e in index.weeks if e.week_start == start), None)
        if (
            not entry
            or entry.file != f"weeks/{start}-r{entry.revision}.json"
            or start != max(e.week_start for e in index.weeks)
        ):
            raise DataQualityError("Invalid latest week index")
        week = Board.model_validate_json(lake.read_bytes("export/" + entry.file)).week
        stamp = week.published_at
        if (
            week.week_start != start
            or week.revision != entry.revision
            or week.status != entry.status
            or week.status not in {"complete", "incomplete"}
            or stamp is None
            or stamp.tzinfo is None
            or stamp > now
        ):
            raise DataQualityError("Invalid weekly publication")
        return f"{tag} week {start} published {stamp.isoformat()}", now - stamp > MAX_AGE


def monitor_status(store: SnapshotStore, now: datetime) -> tuple[str, str]:
    try:
        detail, stale = freshness(store, now)
    except Exception:
        return "monitor_error", "Could not verify publication age"
    return ("stale_publication" if stale else "fresh"), detail


def validate_context(ref: str | None, event: str | None) -> None:
    if ref not in {"refs/heads/v2", "refs/heads/main"} or event not in {
        "workflow_dispatch",
        "schedule",
    }:
        raise ConfigError("Expected dispatch or schedule on v2 or main")


def handoff(root: Path, published: int, sha: str, *, legacy: bool = True) -> dict[str, str]:
    """Only export the final checkpoint of this run, never a discovered latest release."""
    if not published:
        return {}
    directory = root / "ops/handoff"
    if legacy and not directory.exists():  # Older fixtures stored both payloads together.
        directory = root / "ops/runs"
    files = list(directory.glob("*.json"))
    if len(files) != 1:
        raise DataQualityError("Expected exactly one weekly handoff")
    metrics = files[0]
    record = json.loads(metrics.read_bytes())
    if directory.name == "runs" and "publication_status" in record:
        raise DataQualityError("Optional telemetry cannot replace the weekly handoff")
    tag = guard(PROFILE.tag_prefix + record["snapshot_id"])
    run_id = record["run_id"]
    if (
        not is_run_id(run_id)
        or metrics.stem != run_id
        or record["reason"] != "complete"
        or record["weeks_published"] != published
        or record["git_sha"] != sha
        or (root / "latest").read_text(encoding="ascii") != record["snapshot_id"]
    ):
        raise DataQualityError("Invalid weekly handoff")
    return {"snapshot_id": tag, "source_run": run_id}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["monitor", "weekly", "backfill"])
    mode = parser.parse_args().mode
    event = os.environ.get("GITHUB_EVENT_NAME")
    validate_context(os.environ.get("GITHUB_REF"), event)
    if mode == "backfill" and event != "workflow_dispatch":
        raise ConfigError("Backfill requires manual dispatch")
    if mode != "monitor" and not enabled():
        raise ConfigError("V2 publishing disabled")
    repo = os.environ["GITHUB_REPOSITORY"]
    root = Path(os.environ["RUNNER_TEMP"]) / "weekly-v2"
    with closing(
        WeeklyReleases(
            repo, os.environ["GITHUB_TOKEN"], user_agent=f"WikiTrends (https://github.com/{repo})"
        )
    ) as backend:
        store = SnapshotStore(backend, tag_prefix=PROFILE.tag_prefix)
        if mode == "monitor":
            status, detail = monitor_status(store, utcnow())
            print(detail)
            with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf8") as output:
                print(f"status={status}", f"detail={detail}", sep="\n", file=output)
            return 0
        scheduled = (
            mode == "weekly"
            and event == "schedule"
            and os.environ["GITHUB_REF"] == "refs/heads/main"
        )
        counts = run(root, mode, destination=store, scheduled=scheduled)
        if counts.reason != "complete":
            return 1
        if scheduled:
            values = handoff(root, counts.weeks_published, os.environ["GITHUB_SHA"], legacy=False)
            with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf8") as output:
                for key, value in values.items():
                    print(f"{key}={value}", file=output)
            if not values:
                print("No published week changed; skipping Pages")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
