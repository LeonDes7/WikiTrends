"""Optional V2 run evidence. The snapshot ledger only records published/repaired
boards at successful checkpoint boundaries. It cannot describe a crash before a
publication or its own final upload. Full run records belong in Actions artifacts.
Stage times are inclusive (checkpointing can interrupt collection). Export timing
covers preparation and encoding, excluding the final atomic write.
"""

import json
import logging
from collections import defaultdict
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict

from wikitrends.lake.local import LocalLake, sha256_file
from wikitrends.snapshots.store import PublishResult

LEDGER = "ops/telemetry_ledger.json"
LIMIT = 262144
MAX_RUNS = 200
SUMMARY_LIMIT = 65536
WINDOW = timedelta(weeks=52)
LOG = logging.getLogger(__name__)


class LedgerEntry(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    # Legacy v1 checkpoints did not record status. Never infer it retrospectively.
    publication_status: Literal["partial", "published"] | None = None
    run_id: str
    at: datetime
    weeks_published: int
    weeks_revised: int
    records_published: int
    stored_days: int
    expected_days: int
    missing_dates: list[str]
    recovered_dates: list[str]
    weeks_withheld: int
    requests: int
    retries: int
    warnings: list[str]
    blocking_checks: dict[str, Literal["pass", "fail"]]
    stage_seconds: dict[str, float]


class Ledger(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: Literal[1]
    runs: list[LedgerEntry]


def append(prior: bytes | None, entry: LedgerEntry) -> bytes:
    ledger = (
        Ledger.model_validate_json(prior)
        if prior is not None
        else Ledger(schema_version=1, runs=[])
    )
    by_id = {r.run_id: r for r in ledger.runs}
    by_id[entry.run_id] = entry
    ordered = sorted(by_id.values(), key=lambda r: (r.at, r.run_id))
    cutoff = ordered[-1].at - WINDOW
    ledger.runs = [r for r in ordered[-MAX_RUNS:] if r.at > cutoff]
    while ledger.runs:
        body = ledger.model_dump_json().encode()
        if len(body) <= LIMIT:
            return body
        ledger.runs.pop(0)
    raise ValueError("Ledger entry exceeds size limit")


# Group statuses are outcomes of existing validators, not independently inferred subchecks.
CHECK_SCOPE = {
    "weekly_gate": "Board schema, coverage, applicable daily volume, dates, uniqueness and ranks",
    "restore_verify": "Restored Silver/Gold schemas, JSON parity, dates, uniqueness and ranks",
    "staging_verify": "Retained Silver/Gold parity and index verification before remote publish",
    "snapshot_integrity": "Snapshot storage and commit",
    "restore_integrity": "Restore and preparation",
}


class Telemetry:
    def __init__(self, clock: Callable[[], float]):
        self.clock = clock
        self.stages: dict[str, float] = defaultdict(float)
        self.checks: dict[str, Literal["pass", "fail"]] = {}
        self.warnings: list[str] = []
        self.committed = 0
        self.reuse: dict[str, int] | None = None
        self.parent: dict[str, tuple[str, int]] | None = None

    def warn(self, code: str) -> None:
        if code not in self.warnings:
            self.warnings.append(code)
            LOG.warning('{"event":"weekly_warning","code":"%s"}', code)

    @contextmanager
    def optional(self, code: str) -> Iterator[None]:
        try:
            yield
        except Exception:
            # Never include exception bodies, upstream data or credentials.
            self.warn(code)

    @contextmanager
    def stage(self, name: str, check: str | None = None) -> Iterator[None]:
        start = None
        with self.optional("timing_unavailable"):
            start = self.clock()
        try:
            yield
        except Exception:
            if check:
                self.checks[check] = "fail"
            raise
        else:
            if check:
                self.checks[check] = "pass"
        finally:
            if start is not None:
                with self.optional("timing_unavailable"):
                    self.stages[name] += self.clock() - start

    def stage_ledger(
        self, lake: LocalLake, staging: LocalLake, entry: Callable[[], LedgerEntry]
    ) -> None:
        with self.optional("ledger_unavailable"):
            prior = lake.read_bytes(LEDGER) if lake.exists(LEDGER) else None
            staging.write_bytes(LEDGER, append(prior, entry()))

    def fingerprint(self, lake: LocalLake) -> None:
        """Compare logical files from the verified restore, without extra API calls."""
        self.parent = None
        with self.optional("reuse_unavailable"):
            self.parent = {
                k: (sha256_file(lake.path(k)), lake.path(k).stat().st_size)
                for k in lake.iter_keys()
                if k != LEDGER
            }

    def published(self, result: PublishResult, staging: LocalLake) -> None:
        prior = self.parent
        self.fingerprint(staging)
        if result.parent_id is not None and result.created:
            self.reuse = {
                "files_total": result.files_total,
                "bytes_total": result.bytes_total,
                "unique_blobs_reused": result.blobs_reused,
                "new_blob_bytes": result.bytes_uploaded,
            }
            if prior is not None and self.parent is not None:
                matches = [
                    size
                    for k, (digest, size) in self.parent.items()
                    if prior.get(k) == (digest, size)
                ]
                self.reuse.update(
                    data_files_reused=len(matches),
                    data_bytes_reused=sum(matches),
                    data_files=len(self.parent),
                    data_bytes=sum(v[1] for v in self.parent.values()),
                )


def summary(root: Path, output: Path) -> None:
    """Fail the optional summary step visibly. The workflow annotates its outcome."""
    (path,) = (root / "ops/runs").glob("*.json")
    text = json.dumps(json.loads(path.read_bytes()), indent=2, sort_keys=True)
    body = "### Weekly telemetry\n\n```json\n" + text + "\n```\n"
    if len(body.encode()) > SUMMARY_LIMIT:
        body = "### Weekly telemetry\n\nSummary truncated. See the run artifact for details.\n"
    try:
        with output.open("a", encoding="utf-8", newline="\n") as stream:
            stream.write(body)
    except OSError:
        LOG.warning('{"event":"weekly_warning","code":"summary_write_failed"}')
        raise
