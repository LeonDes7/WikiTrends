"""Audit an isolated CLI restore against a separately obtained immutable manifest."""

import argparse
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from wikitrends.cli import main as cli
from wikitrends.lake.local import sha256_file
from wikitrends.runctx import utcnow
from wikitrends.snapshots.models import SnapshotManifest


def reconcile(root: Path, manifest: SnapshotManifest) -> dict[str, object]:
    if not root.is_dir():
        raise ValueError("Expected a restored directory")
    expected = {entry.path: entry for entry in manifest.files}
    paths = {p.relative_to(root).as_posix(): p for p in root.rglob("*") if p.is_file()}
    hashes = {key: sha256_file(p) for key, p in paths.items()}
    sizes = {key: p.stat().st_size for key, p in paths.items()}
    differences = []
    for key in sorted(expected.keys() | paths.keys()):
        if key not in expected:
            differences.append({"path": key, "kind": "extra"})
        elif key not in paths:
            differences.append({"path": key, "kind": "missing"})
        else:
            if sizes[key] != expected[key].bytes:
                differences.append({"path": key, "kind": "size"})
            if hashes[key] != expected[key].sha256:
                differences.append({"path": key, "kind": "digest"})
    return {
        "release": "lake-" + manifest.snapshot_id,
        "checked_at": utcnow().isoformat(),
        "files": len(paths),
        "bytes": sum(sizes.values()),
        "sha256_by_path": hashes,
        "bytes_by_path": sizes,
        "manifest_files": len(expected),
        "manifest_bytes": manifest.total_bytes,
        "differences": differences,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    manifest = SnapshotManifest.model_validate_json(args.manifest.read_bytes())
    with TemporaryDirectory() as tmp:
        os.environ["WIKITRENDS_LAKE__ROOT"] = tmp
        status = cli(["snapshot", "restore", "--id", manifest.snapshot_id])
        result = reconcile(Path(tmp), manifest)
        with args.report.open("x", encoding="utf8") as output:
            json.dump(result, output, indent=2, sort_keys=True)
    # The CLI's own run record is deliberately included in the raw differences.
    return status


if __name__ == "__main__":
    raise SystemExit(main())
