"""``wikitrends`` command-line interface.

Human/machine output goes to stdout as JSON; logs go to stderr as JSON lines.
"""

from __future__ import annotations

import json
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
from typing import Annotated, Any

import typer

from wikitrends import __version__, refresh
from wikitrends.config import Settings, load_settings
from wikitrends.errors import ExitCode, NotImplementedYetError, WikiTrendsError
from wikitrends.export import writer
from wikitrends.http.client import BudgetExhaustedError
from wikitrends.ingest import commands
from wikitrends.ingest.compact import compact
from wikitrends.ingest.study import reconcile
from wikitrends.lake.local import LocalLake
from wikitrends.logs import (
    configure_logging,
    get_logger,
    log_event,
    register_secret,
    set_run_id,
    step,
)
from wikitrends.ops.metrics import RunRecorder
from wikitrends.quality.gate import gate
from wikitrends.runctx import git_sha, new_run_id, utcnow
from wikitrends.snapshots import build_store
from wikitrends.warehouse import build

app = typer.Typer(
    name="wikitrends",
    help="WikiTrends data pipeline.",
    no_args_is_help=True,
    add_completion=False,
    pretty_exceptions_enable=False,
)
config_app = typer.Typer(help="Inspect and validate configuration.", no_args_is_help=True)
snapshot_app = typer.Typer(
    help="Versioned lake snapshots: publish, list, restore, rollback, prune.", no_args_is_help=True
)
app.add_typer(config_app, name="config")
app.add_typer(snapshot_app, name="snapshot")

_log = get_logger("cli")


@dataclass
class _State:
    config_path: Path | None
    run_id: str
    _settings: Settings | None = None

    @property
    def settings(self) -> Settings:
        if self._settings is None:
            self._settings = load_settings(self.config_path)
            if self._settings.github_token:
                register_secret(self._settings.github_token.get_secret_value())
        return self._settings


def _state(ctx: typer.Context) -> _State:
    obj = ctx.find_root().obj
    assert isinstance(obj, _State)  # noqa: S101 - set by the callback
    return obj


def _emit(data: Any) -> None:
    typer.echo(json.dumps(data, indent=2, default=str, sort_keys=True))


@contextmanager
def _recorded(ctx: typer.Context, command: str) -> Iterator[RunRecorder]:
    st = _state(ctx)
    lake = LocalLake(st.settings.lake_root)
    with step(command), RunRecorder(lake, st.run_id, command, git_sha()) as rec:
        yield rec


@app.callback()
def _root(
    ctx: typer.Context,
    config: Annotated[
        Path | None, typer.Option("--config", help="Path to pipeline.yaml (default: auto-detect).")
    ] = None,
    log_level: Annotated[
        str, typer.Option("--log-level", help="DEBUG, INFO, WARNING, ERROR.")
    ] = "INFO",
) -> None:
    run_id = new_run_id()
    set_run_id(run_id)
    configure_logging(log_level)
    ctx.obj = _State(config_path=config, run_id=run_id)


@app.command()
def version() -> None:
    """Print the pipeline version."""
    typer.echo(__version__)


# -- config ------------------------------------------------------------------------------
@config_app.command("show")
def config_show(ctx: typer.Context) -> None:
    """Print effective settings (secrets are never shown)."""
    _emit(_state(ctx).settings.public_dump())


@config_app.command("validate")
def config_validate(
    ctx: typer.Context,
    require_contact: Annotated[
        bool, typer.Option(help="Also require the User-Agent contact (needed for Wikimedia calls).")
    ] = False,
) -> None:
    """Validate configuration and exit non-zero on problems."""
    s = _state(ctx).settings
    result: dict[str, Any] = {"valid": True}
    if require_contact:
        result["user_agent"] = s.user_agent_string()
    _emit(result)


# -- snapshots ---------------------------------------------------------------------------
@snapshot_app.command("publish")
def snapshot_publish(
    ctx: typer.Context,
    prefix: Annotated[
        list[str] | None, typer.Option("--prefix", help="Only include keys under this prefix.")
    ] = None,
    carry_forward: Annotated[
        bool, typer.Option("--carry-forward", help="Keep unrestored parent files.")
    ] = False,
    delete_paths: Annotated[
        list[str] | None,
        typer.Option(
            "--delete",
            metavar="PATH",
            help="Omit an unrestored parent key with --carry-forward. Repeatable.",
        ),
    ] = None,
    force: Annotated[bool, typer.Option(help="Publish even if nothing changed.")] = False,
) -> None:
    """Publish the working lake as a new valid snapshot (atomic)."""
    st = _state(ctx)
    with _recorded(ctx, "snapshot.publish") as rec:
        store = build_store(st.settings)
        result = store.publish(
            LocalLake(st.settings.lake_root),
            run_id=st.run_id,
            git_sha=git_sha(),
            prefixes=prefix or [""],
            force=force,
            carry_forward=carry_forward,
            delete_paths=delete_paths or (),
        )
        rec.incr("snapshot_files_total", result.files_total)
        rec.incr("snapshot_bytes_total", result.bytes_total)
        rec.incr("snapshot_blobs_uploaded", result.blobs_uploaded)
        rec.incr("bytes_uploaded", result.bytes_uploaded)
        rec.incr("snapshot_blobs_reused", result.blobs_reused)
    _emit(asdict(result))


@snapshot_app.command("list")
def snapshot_list(ctx: typer.Context) -> None:
    """List snapshots with their status."""
    store = build_store(_state(ctx).settings)
    _emit(
        [
            {
                "snapshot_id": s.snapshot_id,
                "status": s.status.value,
                "created_at": s.created_at,
                "updated_at": s.updated_at,
            }
            for s in store.list_snapshots()
        ]
    )


@snapshot_app.command("restore")
def snapshot_restore(
    ctx: typer.Context,
    snapshot_id: Annotated[
        str | None, typer.Option("--id", help="Snapshot id (default: latest valid).")
    ] = None,
    prefix: Annotated[
        list[str] | None, typer.Option("--prefix", help="Only restore keys under this prefix.")
    ] = None,
) -> None:
    """Download a snapshot into the working lake, verifying every file."""
    st = _state(ctx)
    with _recorded(ctx, "snapshot.restore") as rec:
        result = build_store(st.settings).restore(
            LocalLake(st.settings.lake_root), snapshot_id=snapshot_id, prefixes=prefix or [""]
        )
        rec.incr("files_restored", result.files_restored)
        rec.incr("bytes_downloaded", result.bytes_downloaded)
    _emit(asdict(result))


@snapshot_app.command("rollback")
def snapshot_rollback(
    ctx: typer.Context,
    to: Annotated[str, typer.Option("--to", help="Snapshot id to make the latest valid.")],
    yes: Annotated[bool, typer.Option("--yes", help="Confirm the rollback.")] = False,
) -> None:
    """Make an earlier snapshot the latest valid one; newer snapshots become revoked."""
    if not yes:
        raise typer.BadParameter("rollback changes production state; re-run with --yes")
    with _recorded(ctx, "snapshot.rollback"):
        revoked = build_store(_state(ctx).settings).rollback(to)
    _emit({"latest_valid": to, "revoked": revoked})


@snapshot_app.command("prune")
def snapshot_prune(
    ctx: typer.Context,
    apply: Annotated[
        bool, typer.Option("--apply", help="Delete for real (default is a dry run).")
    ] = False,
) -> None:
    """Apply the retention policy (dry run unless --apply)."""
    st = _state(ctx)
    with _recorded(ctx, "snapshot.prune") as rec:
        result = build_store(st.settings).prune(st.settings.retention, dry_run=not apply)
        rec.incr("releases_deleted", len(result.releases_deleted))
        rec.incr("assets_deleted", result.assets_deleted)
    _emit(
        {
            "dry_run": result.dry_run,
            "keep": {k: list(v) for k, v in sorted(result.keep.reasons.items())},
            "delete_releases": sorted(result.gc.delete_releases),
            "prune_assets": {k: sorted(v) for k, v in sorted(result.gc.delete_assets.items())},
            "mark_pruned": sorted(result.gc.mark_pruned),
        }
    )


# -- status ------------------------------------------------------------------------------
@app.command()
def status(ctx: typer.Context) -> None:
    """Working-lake size and file counts, and snapshot state."""
    s = _state(ctx).settings
    lake = LocalLake(s.lake_root)
    by_top: dict[str, dict[str, int]] = {}
    for key in lake.iter_keys():
        top = key.split("/", 1)[0]
        entry = by_top.setdefault(top, {"files": 0, "bytes": 0})
        entry["files"] += 1
        entry["bytes"] += lake.path(key).stat().st_size
    store = build_store(s)
    snaps = store.list_snapshots()
    latest = store.latest_valid()
    counts: dict[str, int] = {}
    for snap in snaps:
        counts[snap.status.value] = counts.get(snap.status.value, 0) + 1
    _emit(
        {
            "lake_root": str(s.lake_root),
            "lake": by_top,
            "snapshot_backend": s.snapshots.backend.value,
            "snapshots": counts,
            "latest_valid": latest.snapshot_id if latest else None,
        }
    )


# -- placeholders for later specs --------------------------------------------------------
def _placeholder(name: str, spec: str, summary: str) -> None:
    def command() -> None:
        raise NotImplementedYetError(f"'{name}' is reserved for {spec}")

    command.__doc__ = f"(Not implemented yet: {spec}.) {summary}"
    app.command(name)(command)


ingest_app = typer.Typer(no_args_is_help=True)
ops_app = typer.Typer(no_args_is_help=True)
app.add_typer(ingest_app, name="ingest")
app.add_typer(ops_app, name="ops")


@ingest_app.command("daily")
def ingest_daily(
    ctx: typer.Context,
    project: str | None = None,
    final_attempt: bool = False,
    budget: int | None = None,
) -> None:
    st = _state(ctx)
    commands.run(
        st.settings, st.run_id, "daily", _emit, project=project, final=final_attempt, budget=budget
    )


@ingest_app.command("seed")
def ingest_seed(ctx: typer.Context, project: str | None = None) -> None:
    st = _state(ctx)
    commands.run(st.settings, st.run_id, "seed", _emit, project=project)


@app.command("backfill")
def run_backfill(
    ctx: typer.Context,
    *,
    source: Annotated[str, typer.Option()],
    start: Annotated[str | None, typer.Option("--from")] = None,
    end: Annotated[str | None, typer.Option("--to")] = None,
    topics: Path | None = None,
    project: str | None = None,
    refresh: bool = False,
    budget: int | None = None,
) -> None:
    st = _state(ctx)
    if source not in ("per_article", "top", "metadata"):
        raise typer.BadParameter("expected per_article, top or metadata")
    commands.run(
        st.settings,
        st.run_id,
        "backfill",
        _emit,
        source=source,
        start=date.fromisoformat(start) if start else None,
        end=date.fromisoformat(end) if end else None,
        topics=topics,
        project=project,
        refresh=refresh,
        budget=budget,
    )


@ops_app.command("compact")
def ops_compact(ctx: typer.Context, month: str | None = None) -> None:
    st = _state(ctx)
    lake = LocalLake(st.settings.lake_root)
    today = utcnow().date()
    store = build_store(st.settings)
    with _recorded(ctx, "ops.compact"):
        deleted = commands.restore(st.settings, store, lake, daily_run=True)
        deleted.update(compact(lake, today, st.settings.ingest.bronze_dump_retention_days, month))
    if deleted:
        store.publish(
            lake, run_id=st.run_id, git_sha=git_sha(), carry_forward=True, delete_paths=deleted
        )
    _emit({"deleted": sorted(deleted)})


@app.command()
def transform(ctx: typer.Context, allow_shrink: bool = False) -> None:
    """Build, test and promote silver and gold."""
    st = _state(ctx)
    with _recorded(ctx, "transform"):
        _emit(build.transform(st.settings, st.run_id, allow_shrink=allow_shrink))


@app.command()
def validate(ctx: typer.Context, allow_shrink: bool = False) -> None:
    """Check the working lake without modifying it."""
    s = _state(ctx).settings
    day, counts = gate(s, s.lake_root, allow_shrink=allow_shrink)
    _emit({"as_of": day, **counts})


_placeholder(
    "rebuild", "a future Spec (use transform for full rebuilds)", "Re-derive selected partitions."
)


@app.command()
def export(ctx: typer.Context, out: Path | None = None) -> None:
    """Validate and publish the local data/v1 JSON directory."""
    st = _state(ctx)
    target = out or st.settings.resolve_path(Path(".export"))
    writer.export(st.settings, target, st.run_id)
    _emit({"out": target})


@app.command()
def run(
    ctx: typer.Context,
    project: str | None = None,
    final_attempt: bool = False,
    out: Path | None = None,
    allow_shrink: bool = False,
) -> None:
    """Rebuild from daily observations and publish only after validation."""
    st = _state(ctx)
    result = refresh.daily_run(
        st.settings,
        st.run_id,
        project=project,
        final=final_attempt,
        out=out or st.settings.resolve_path(Path(".export")),
        allow_shrink=allow_shrink,
    )
    _emit(result)


study_app = typer.Typer(no_args_is_help=True)
app.add_typer(study_app, name="study")


@study_app.command("reconcile")
def study_reconcile(
    ctx: typer.Context, sample: Path | None = None, dates: Path | None = None
) -> None:
    st = _state(ctx)
    root = st.settings.resolve_path(Path("research/reconcile"))
    with _recorded(ctx, "study.reconcile"):
        reconcile(st.settings, sample or root / "sample.yaml", dates or root / "dates.yaml")


def main(argv: list[str] | None = None) -> int:
    """Entry point; maps expected errors to exit codes (see ``wikitrends.errors.ExitCode``)."""
    try:
        result = app(args=argv, standalone_mode=False)
    except BudgetExhaustedError as exc:
        log_event(_log, "budget_exhausted", message=str(exc))
        return 0
    except WikiTrendsError as exc:
        log_event(_log, "command_failed", level=40, error=type(exc).__name__, message=str(exc))
        typer.echo(f"error: {exc}", err=True)
        return int(exc.exit_code)
    except typer.Abort:
        return 130
    except typer.Exit as exc:
        return int(exc.exit_code)
    except typer.TyperException as exc:  # usage errors (bad options, missing --yes, ...)
        show = getattr(exc, "show", None)
        if callable(show):
            show()
        else:  # pragma: no cover - defensive
            typer.echo(f"error: {exc}", err=True)
        return int(getattr(exc, "exit_code", 2))
    # With standalone_mode=False, --help and similar return an exit code instead of raising.
    return int(result) if isinstance(result, int) else int(ExitCode.OK)


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
