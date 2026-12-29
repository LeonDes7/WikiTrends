"""Run metrics: one Parquet record per pipeline command under ``ops/runs/``.

Components call :func:`incr` (a no-op outside a recorded run), so later specs can count HTTP
requests, bytes and files without passing a recorder around.
"""

from __future__ import annotations

import contextlib
import secrets
import sys
import time
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from types import TracebackType
from typing import Self

import duckdb

from wikitrends import __version__
from wikitrends.errors import BudgetExhaustedError, WikiTrendsError
from wikitrends.lake.local import TEMP_SUFFIX, LocalLake
from wikitrends.runctx import utcnow

RUNS_PREFIX = "ops/runs"
_current: ContextVar[RunRecorder | None] = ContextVar("run_recorder", default=None)


def peak_rss_bytes() -> int | None:
    """Peak resident memory of this process so far (None if unavailable)."""
    if sys.platform == "win32":
        try:
            import psutil  # noqa: PLC0415 - Windows-only dependency
        except ImportError:  # pragma: no cover
            return None
        return int(psutil.Process().memory_info().peak_wset)
    import resource  # noqa: PLC0415 - POSIX only

    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return int(peak if sys.platform == "darwin" else peak * 1024)  # Linux reports KiB


def incr(name: str, amount: int = 1) -> None:
    recorder = _current.get()
    if recorder is not None:
        recorder.incr(name, amount)


def run_key(run_id: str) -> str:
    return f"{RUNS_PREFIX}/run={run_id}.parquet"


@dataclass
class RunRecorder:
    lake: LocalLake
    run_id: str
    command: str
    git_sha: str
    counters: dict[str, int] = field(default_factory=dict)
    started_at: datetime = field(default_factory=utcnow)
    status: str = "running"
    exit_code: int | None = None
    error_class: str | None = None
    _t0: float = field(default_factory=time.perf_counter, repr=False)
    _token: object | None = field(default=None, repr=False)

    def incr(self, name: str, amount: int = 1) -> None:
        self.counters[name] = self.counters.get(name, 0) + amount

    def __enter__(self) -> Self:
        self._token = _current.set(self)
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        if self._token is not None:
            _current.reset(self._token)  # type: ignore[arg-type]
        if isinstance(exc, BudgetExhaustedError):
            self.status, self.exit_code = "budget_exhausted", 0
        elif exc is None:
            self.status, self.exit_code = "success", 0
        else:
            self.status = "failed"
            self.error_class = type(exc).__name__
            self.exit_code = int(exc.exit_code) if isinstance(exc, WikiTrendsError) else 1
        self.write()

    def write(self) -> Path:
        finished = utcnow()
        duration = time.perf_counter() - self._t0
        dest = self.lake.path(run_key(self.run_id))
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_name(f".{dest.name}.{secrets.token_hex(4)}{TEMP_SUFFIX}")
        names = sorted(self.counters)
        con = duckdb.connect()
        try:
            con.execute(
                """
                create table run as select
                    ?::varchar as run_id, ?::varchar as command, ?::varchar as status,
                    ?::integer as exit_code, ?::varchar as error_class, ?::varchar as git_sha,
                    ?::varchar as pipeline_version, ?::timestamptz as started_at,
                    ?::timestamptz as finished_at, ?::double as duration_s,
                    ?::bigint as peak_rss_bytes, ?::varchar as platform, ?::varchar as python,
                    map(?::varchar[], ?::bigint[]) as counters
                """,
                [
                    self.run_id,
                    self.command,
                    self.status,
                    self.exit_code,
                    self.error_class,
                    self.git_sha,
                    __version__,
                    self.started_at,
                    finished,
                    duration,
                    peak_rss_bytes(),
                    sys.platform,
                    sys.version.split()[0],
                    names,
                    [self.counters[n] for n in names],
                ],
            )
            target = tmp.as_posix().replace("'", "''")  # COPY does not accept bound parameters
            con.execute(f"copy run to '{target}' (format parquet, compression zstd)")
        finally:
            con.close()
        try:
            tmp.replace(dest)
        finally:
            with contextlib.suppress(FileNotFoundError):
                tmp.unlink()
        return dest
