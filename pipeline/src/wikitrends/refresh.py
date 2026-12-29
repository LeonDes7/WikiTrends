"""Single-writer daily refresh. Failed runs leave the working lake and site untouched."""

import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

from wikitrends.config import Settings, SnapshotBackendKind
from wikitrends.errors import ConfigError, StorageError
from wikitrends.export import writer
from wikitrends.ingest import commands
from wikitrends.lake.local import LocalLake
from wikitrends.ops.metrics import RunRecorder
from wikitrends.quality.gate import gate
from wikitrends.runctx import git_sha, new_run_id
from wikitrends.snapshots import build_store
from wikitrends.warehouse import build


def daily_run(
    settings: Settings,
    run_id: str,
    *,
    project: str | None,
    final: bool,
    out: Path,
    allow_shrink: bool,
) -> dict[str, object]:
    if project and project != settings.ingest.projects[0]:
        raise ConfigError("daily analytics require the configured primary project")
    root = settings.lake_root
    remote = settings.snapshots.backend == SnapshotBackendKind.GITHUB_RELEASE
    if out.resolve().is_relative_to(root) or root.is_relative_to((out / "data").resolve()):
        raise ConfigError("export and lake directories must be separate")
    try:
        root.parent.mkdir(parents=True, exist_ok=True)
        out.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=root.parent) as tmp, TemporaryDirectory(dir=out) as dest:
            work = Path(tmp) / "lake"
            if not remote and root.exists():
                shutil.copytree(root, work)
            cfg = settings.model_copy(
                update={"lake": settings.lake.model_copy(update={"root": work})}
            )
            deleted = commands.run(
                cfg,
                new_run_id(),
                "daily",
                lambda _: None,
                project=project,
                final=final,
                unified=True,
            )
            lake = LocalLake(work)
            sha = git_sha()
            with RunRecorder(lake, run_id, "transform", sha):
                build.transform(cfg, run_id, allow_shrink=allow_shrink)
                day, counts = gate(cfg, work, allow_shrink=allow_shrink)
            writer.export(cfg, Path(dest), run_id)
            pairs = [(Path(dest) / "data/v1", out / "data/v1")]
            if remote:
                build_store(cfg).publish(
                    lake,
                    run_id=run_id,
                    git_sha=sha,
                    carry_forward=True,
                    delete_paths=sorted(deleted),
                )
            else:
                pairs.extend(
                    (work / k, root / k) for k in ("bronze", "ops", "state", "silver", "gold")
                )
            build.promote(pairs)
    except OSError as exc:
        raise StorageError(str(exc)) from exc
    return {"run_id": run_id, "as_of": day, "out": out, **counts}
