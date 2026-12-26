"""Restore one pinned V2 release into a fresh snapshot directory for the web build."""

import argparse
import os
import re
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from wikitrends.errors import WikiTrendsError
from wikitrends.lake.local import LocalLake
from wikitrends.runctx import is_run_id
from wikitrends.snapshots.store import SnapshotStore

from .operations import WeeklyReleases
from .settings import PROFILE, guard
from .verify import verify


def snapshot_tag(value: str) -> str:
    if not re.fullmatch(r"v2lake-[A-Za-z0-9._-]+", value):
        raise ValueError("Expected a v2lake- snapshot ID")
    return value


def restore(store: SnapshotStore, tag: str, parent: Path) -> Path:
    if store.tag_prefix != PROFILE.tag_prefix:
        raise ValueError("Expected a V2 store")
    target = parent / snapshot_tag(tag)
    if target.exists() or target.is_symlink():
        raise FileExistsError(target)
    with TemporaryDirectory(dir=parent) as tmp:
        lake = LocalLake(Path(tmp) / "lake")
        # A fresh lake forces a size and SHA-256 check for every manifest entry.
        store.restore(lake, snapshot_id=tag.removeprefix(PROFILE.tag_prefix))
        verify(lake)
        lake.root.rename(target)
    return target


def verify_source(store: SnapshotStore, tag: str, run_id: str, sha: str) -> None:
    sid = guard(tag).removeprefix(PROFILE.tag_prefix)
    manifest = store.read_manifest(store.get(sid))
    if not is_run_id(run_id) or manifest.run_id != run_id or manifest.git_sha != sha:
        raise ValueError("Snapshot does not belong to this scheduled run")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--id", required=True, type=snapshot_tag)
    parser.add_argument("--output", required=True, type=Path, help="Existing parent directory")
    parser.add_argument("--source-run", help="Require the scheduled pipeline run and CI SHA")
    args = parser.parse_args()
    repo = os.environ["GITHUB_REPOSITORY"]
    with closing(
        WeeklyReleases(
            repo,
            os.environ.get("GITHUB_TOKEN"),
            user_agent=f"WikiTrends (https://github.com/{repo})",
        )
    ) as backend:
        try:
            store = SnapshotStore(backend, tag_prefix=PROFILE.tag_prefix)
            if args.source_run is not None:
                verify_source(store, args.id, args.source_run, os.environ["GITHUB_SHA"])
            path = restore(store, args.id, args.output)
        except (WikiTrendsError, OSError, ValueError) as error:
            parser.error(str(error))
        print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
