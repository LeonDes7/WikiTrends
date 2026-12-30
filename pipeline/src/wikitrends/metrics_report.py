"""Offline V2 metrics. Run python -m wikitrends.metrics_report --help."""

import argparse
import gzip
import json
import xml.etree.ElementTree as ET
import zlib
from collections import Counter
from collections.abc import Iterator, Sequence
from datetime import UTC, date, datetime, timedelta
from http import HTTPStatus
from pathlib import Path
from typing import Literal

import duckdb
from pydantic import BaseModel, ConfigDict, JsonValue, TypeAdapter, ValidationError

from wikitrends.errors import WikiTrendsError
from wikitrends.lake.local import LocalLake, sha256_file
from wikitrends.snapshots.models import FileEntry, SnapshotManifest
from wikitrends.sources.contracts import top
from wikitrends.weekly.collect import Day
from wikitrends.weekly.plan import monday
from wikitrends.weekly.settings import PROJECT, guard
from wikitrends.weekly.verify import verify


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Coverage(Contract):
    start: date
    end: date
    calendar_days: int
    stored_days: int
    missing_dates: list[date]
    coverage_pct: float
    raw_calendar_weeks: int
    complete_weeks: int
    raw_observations: int


class Transition(Contract):
    reused_files: int
    reused_bytes: int
    reused_files_pct: float
    reused_bytes_pct: float
    new_blob_bytes: int
    new_blobs: int
    recovered_dates: list[date]
    recovery_pct: float | None


class Layers(Contract):
    silver_rows: int
    silver_titles: int
    duplicate_flags: int
    gold_rows: int
    gold_partitions: int
    distinct_page_ids: int
    null_page_ids: int
    ranked_article_keys: int
    gold_start: date | None
    gold_end: date | None
    week_status: dict[str, int]
    parquet_ratios: dict[str, float | None]


class Report(Contract):
    schema_version: Literal[1]
    tool_version: str
    measurement_date: date
    child_release: str
    parent_release: str | None
    manifest_sha256: dict[str, str]
    denominators: dict[str, int]
    scope_notes: list[str]
    coverage: Coverage
    parent_coverage: Coverage | None
    transition: Transition | None
    layers: Layers
    layer_bytes: dict[str, int]
    derived: dict[str, float | None]
    job_evidence: dict[str, JsonValue] | None
    junit: dict[str, dict[str, int]] | None
    unavailable: dict[str, str]


def manifest(cache: Path, tag: str) -> SnapshotManifest:
    sid = guard(tag).removeprefix("v2lake-")
    m = SnapshotManifest.model_validate_json((cache / (sid + ".json")).read_bytes())
    if m.snapshot_id != sid:
        raise ValueError(f"Manifest ID does not match {tag}")
    return m


def blob(cache: Path, f: FileEntry) -> Path:
    path = cache / f.sha256
    if path.stat().st_size != f.bytes:
        raise ValueError(f"Length mismatch for {f.path}")
    if sha256_file(path) != f.sha256:
        raise ValueError(f"SHA-256 mismatch for {f.path}")
    return path


class EvidenceLake(LocalLake):
    """Expose already verified cache entries to the existing read-only weekly verifier."""

    def __init__(self, cache: Path, m: SnapshotManifest, *, bronze_only: bool = False) -> None:
        super().__init__(cache)
        self.paths = {
            f.path: blob(cache, f)
            for f in m.files
            if not bronze_only or f.path.startswith("bronze/")
        }

    def path(self, key: str) -> Path:
        return self.paths[key]

    def iter_keys(self, prefix: str = "") -> Iterator[str]:
        return (key for key in self.paths if key.startswith(prefix))


def days(lake: EvidenceLake, m: SnapshotManifest) -> dict[date, Day]:
    result: dict[date, Day] = {}
    for f in m.files:
        if not f.path.startswith(("bronze/top_day/", "bronze/rejected/")):
            continue
        day = Day.model_validate_json(gzip.decompress(lake.read_bytes(f.path)))
        if day.object_key != f.path or Path(f.path).name != f"{day.date}.json.gz":
            raise ValueError(f"Invalid Bronze date or key in {f.path}")
        if day.status == "stored":
            count = len(top(day.payload, PROJECT, day.date).articles)
            if count != day.rows or day.http_status != HTTPStatus.OK:
                raise ValueError(f"Invalid stored rows for {day.date}")
        # Rejected attempts can coexist with a subsequent stored day.
        if day.date not in result or day.status != "rejected":
            result[day.date] = day
    return result


def pct(x: int, y: int) -> float:
    return round(100 * x / y, 4)


def coverage(daily: dict[date, Day]) -> Coverage:
    if not daily:
        raise ValueError("No Bronze daily evidence in manifest")
    start, end = min(daily), max(daily)
    span = (end - start).days + 1
    stored = {d for d, r in daily.items() if r.status == "stored"}
    calendar = {start + timedelta(days=i) for i in range(span)}
    weeks = Counter(monday(d) for d in stored)
    return Coverage(
        start=start,
        end=end,
        calendar_days=span,
        stored_days=len(stored),
        missing_dates=sorted(calendar - stored),
        coverage_pct=pct(len(stored), span),
        raw_calendar_weeks=len({monday(d) for d in calendar}),
        complete_weeks=sum(n == timedelta(weeks=1).days for n in weeks.values()),
        raw_observations=sum(daily[d].rows or 0 for d in stored),
    )


def transition(
    old: SnapshotManifest, m: SnapshotManifest, before: Coverage, now: Coverage
) -> Transition:
    if m.parent_id != old.snapshot_id:
        raise ValueError("Child manifest does not reference the supplied parent")
    previous = {(f.path, f.sha256, f.stored_in, f.bytes) for f in old.files}
    reused = [f for f in m.files if (f.path, f.sha256, f.stored_in, f.bytes) in previous]
    new = {f.sha256: f.bytes for f in m.files if f.stored_in == m.snapshot_id}
    if not m.total_bytes:
        raise ValueError("Empty child snapshot")
    saved = sum(f.bytes for f in reused)
    fixed = [
        d for d in before.missing_dates if now.start <= d <= now.end and d not in now.missing_dates
    ]
    return Transition(
        reused_files=len(reused),
        reused_bytes=saved,
        reused_files_pct=pct(len(reused), len(m.files)),
        reused_bytes_pct=pct(saved, m.total_bytes),
        new_blob_bytes=sum(new.values()),
        new_blobs=len(new),
        recovered_dates=fixed,
        recovery_pct=pct(len(fixed), len(before.missing_dates)) if before.missing_dates else None,
    )


def layers(lake: EvidenceLake) -> Layers:
    idx, _ = verify(lake)
    ratios: dict[str, float | None] = {}
    with duckdb.connect(config={"threads": 1}) as db:
        for layer in ("silver", "gold"):
            paths = [
                str(p)
                for k, p in lake.paths.items()
                if k.startswith(layer + "/") and k.endswith(".parquet")
            ]
            if not paths:
                raise ValueError(f"No {layer} Parquet partitions in child snapshot")
            db.read_parquet(paths).create_view(layer)
            u, c = db.execute(
                "select sum(total_uncompressed_size),sum(total_compressed_size) "
                "from parquet_metadata(?)",
                [paths],
            ).fetchall()[0]
            ratios[layer] = round(u / c, 4) if c else None
        silver, unique, flags, titles = db.execute(
            "select count(*),count(distinct (date,title_key)),countif(duplicate_resolved),"
            "count(distinct title_key) from silver"
        ).fetchall()[0]
        if unique != silver:
            raise ValueError("Repeated Silver key")
        gold, ids, nulls, keys = db.execute(
            "select count(*),count(distinct page_id),countif(page_id is null),"
            "count(distinct article_id) from gold"
        ).fetchall()[0]
    return Layers(
        silver_rows=silver,
        silver_titles=titles,
        duplicate_flags=flags,
        gold_rows=gold,
        gold_partitions=len(idx.weeks),
        distinct_page_ids=ids,
        null_page_ids=nulls,
        ranked_article_keys=keys,
        gold_start=idx.window_start,
        gold_end=idx.window_end,
        week_status=dict(Counter(w.status for w in idx.weeks)),
        parquet_ratios=ratios,
    )


def junit(paths: list[Path]) -> dict[str, dict[str, int]]:
    counts: Counter[str] = Counter()
    passed: Counter[str] = Counter()
    if len({p.resolve() for p in paths}) != len(paths):
        raise ValueError("Duplicate --junit-xml input")
    for xml in paths:
        text = xml.read_text(encoding="utf-8-sig")
        if "<!DOCTYPE" in text:
            raise ValueError(f"Unsupported JUnit DOCTYPE in {xml}")
        suite = ET.fromstring(text)  # noqa: S314 - UTF-8 only, DTDs rejected above
        for case in suite.iter("testcase"):
            name = case.get("classname", "")
            category = name.split(".")[1] if name.startswith("tests.") else xml.stem
            if category == "web":
                category = "web Vitest"
            if category.startswith("test_weekly"):
                category = "weekly modules"
            counts[category] += 1
            if all(case.find(k) is None for k in ("skipped", "error", "failure")):
                passed[category] += 1
    result = {k: {"cases": n, "passed": passed[k]} for k, n in counts.items()}
    result["total"] = {"cases": counts.total(), "passed": passed.total()}
    return result


class PublishJob(Contract):
    bytes_published: int
    days_missing: int
    days_rejected: int
    days_stored: int
    duration_s: float
    records_published: int
    resolution_requests: int
    top_requests: int
    top_retries: int
    weeks_published: int


class DeployJob(Contract):
    target: Literal["production", "preview"] | None = None
    complete: bool
    snapshot: str


def actions(cache: Path, logs: dict[str, PublishJob | DeployJob]) -> dict[str, JsonValue]:
    result: dict[str, JsonValue] = {}
    targets: dict[str, Counter[str]] = {}
    for name in ("v2-weekly", "v2-deploy"):
        path = cache / (name + ".json")
        if not path.exists():
            continue
        data = json.loads(path.read_bytes())
        runs = data["workflow_runs"]
        if len(runs) != data["total_count"]:
            raise ValueError(f"Incomplete workflow history in {path}")
        result[name] = dict(Counter(str(r["conclusion"]) for r in runs))
        for run in runs:
            rid = int(run["id"])
            jobs = json.loads((cache / f"{rid}.json").read_bytes())["jobs"]
            for job in jobs:
                jid = str(job["id"])
                record = logs.get(jid)
                if isinstance(record, PublishJob):
                    start = datetime.fromisoformat(run["created_at"])
                    end = datetime.fromisoformat(run["updated_at"])
                    result[jid] = (end - start).total_seconds()
                elif isinstance(record, DeployJob):
                    target = record.target or job["name"]
                    if target in ("production", "preview"):
                        targets.setdefault(target, Counter())[job["conclusion"]] += 1
    for target, counts in targets.items():
        result[target] = {
            "outcomes": dict(counts),
            "success_pct": pct(counts["success"], counts.total()),
        }
    return result


def jobs(path: Path, cache: Path) -> dict[str, JsonValue]:
    logs = TypeAdapter(dict[str, PublishJob | DeployJob]).validate_json(path.read_bytes())
    if not logs or not all(k.isdecimal() for k in logs):
        raise ValueError("Expected evidence keyed by numeric job IDs")
    for record in logs.values():
        if isinstance(record, DeployJob):
            guard("v2lake-" + record.snapshot)
    reports = [r for r in logs.values() if isinstance(r, PublishJob)]
    attempts = sum(r.top_requests for r in reports)
    stored = sum(r.days_stored for r in reports)
    payload = {
        "jobs": {k: v.model_dump(mode="json") for k, v in logs.items()},
        "actions_and_elapsed_seconds": actions(cache, logs) or None,
        "requests": attempts + sum(r.resolution_requests for r in reports) if reports else None,
        "top_retries": sum(r.top_retries for r in reports) if reports else None,
        "top_not_stored": attempts - stored if reports else None,
        "top_stored_pct": pct(stored, attempts) if attempts else None,
        "days_rejected": sum(r.days_rejected for r in reports) if reports else None,
        "published_rows_per_second": {
            k: round(r.records_published / r.duration_s, 3)
            for k, r in logs.items()
            if isinstance(r, PublishJob) and r.duration_s > 0
        },
    }
    return TypeAdapter(dict[str, JsonValue]).validate_python(payload)


def derived(raw: Coverage, stats: Layers) -> dict[str, float | None]:
    result: dict[str, float | None] = {"validation_failures": 0}
    for label, n in (("raw", raw.raw_observations), ("silver", stats.silver_rows)):
        result[label + "_per_week"] = round(n / raw.raw_calendar_weeks, 2)
        result[label + "_per_stored_day"] = (
            round(n / raw.stored_days, 2) if raw.stored_days else None
        )
    result["gold_per_week"] = round(stats.gold_rows / stats.gold_partitions, 2)
    removed = raw.raw_observations - stats.silver_rows
    result["rows_removed"] = removed
    result["rows_removed_pct"] = (
        round(100 * removed / raw.raw_observations, 6) if raw.raw_observations else None
    )
    return result


def measure(args: argparse.Namespace) -> Report:
    cache: Path = args.cache_dir
    m = manifest(cache, args.child_release)
    lake = EvidenceLake(cache, m)
    daily = days(lake, m)
    raw = coverage(daily)
    stats = layers(lake)
    extra = derived(raw, stats)
    extra["immediate_retry_recovery_pct"] = None
    unavailable = {
        "stage_durations": "No per-stage timings in snapshot or operation counters",
        "all_api_success": "Resolution attempt outcomes are not available",
        "cost": "No billing evidence in these inputs",
    }
    before = None
    change = None
    pins = {args.child_release: sha256_file(cache / (m.snapshot_id + ".json"))}
    if args.parent_release:
        old = manifest(cache, args.parent_release)
        pins[args.parent_release] = sha256_file(cache / (old.snapshot_id + ".json"))
        prior = days(EvidenceLake(cache, old, bronze_only=True), old)
        before = coverage(prior)
        change = transition(old, m, before, raw)
        new_keys = {f.path for f in m.files if f.stored_in == m.snapshot_id}
        changed = [d for d in daily.values() if d.object_key in new_keys]
        retries = [d for d in [*prior.values(), *changed] if d.attempts > 1]
        extra["immediate_retry_recovery_pct"] = (
            pct(sum(d.status == "stored" for d in retries), len(retries)) if retries else None
        )
    else:
        unavailable["transition"] = "No --parent-release supplied. Parent coverage is unavailable."
    evidence = jobs(args.job_evidence, cache) if args.job_evidence else None
    tests = junit(args.junit_xml) if args.junit_xml else None
    if evidence is None:
        unavailable["job_evidence"] = "No --job-evidence supplied"
    elif not evidence["actions_and_elapsed_seconds"]:
        unavailable["actions"] = "No cached workflow history supplied"
    if tests is None:
        unavailable["junit"] = "No --junit-xml supplied"
    sizes: Counter[str] = Counter()
    for f in m.files:
        sizes[f.path.split("/")[0]] += f.bytes
    return Report(
        schema_version=1,
        tool_version="1.0.0",
        measurement_date=args.measurement_date,
        child_release=args.child_release,
        parent_release=args.parent_release,
        manifest_sha256=pins,
        coverage=raw,
        parent_coverage=before,
        transition=change,
        layers=stats,
        layer_bytes=dict(sizes),
        denominators={
            "calendar_days": raw.calendar_days,
            "stored_days": raw.stored_days,
            "raw_calendar_weeks": raw.raw_calendar_weeks,
            "gold_partitions": stats.gold_partitions,
            "gold_rows": stats.gold_rows,
            "child_bytes": m.total_bytes,
            "child_files": len(m.files),
        },
        scope_notes=[
            "Bronze counts daily Top-list article observations, not individual pageview events.",
            "Coverage uses stored days / inclusive calendar days. Weeks begin Monday.",
            "Gold counts indexed weekly Parquet rows before audience filtering. Layers overlap.",
            "Distinct non-null Gold page IDs collapse aliases and exclude unresolved nulls.",
            "Reuse matches path, SHA-256, length and storage origin for one transition.",
            "New bytes count unique blobs. Excludes manifests and synthetic benchmarks.",
            "Only parent Bronze is read. Child passes size, SHA-256 and weekly checks.",
            "Parquet ratios divide encoded uncompressed chunk bytes by compressed chunk bytes.",
            "Optional jobs and JUnit cover supplied samples separately from the snapshot totals.",
            "Actions elapsed seconds use creation to update. Job success does not measure uptime.",
            "Immediate retry recovery uses retried parent and newly stored child day records.",
        ],
        derived=extra,
        job_evidence=evidence,
        junit=tests,
        unavailable=unavailable,
    )


def markdown(report: Report) -> str:
    data = report.model_dump(mode="json")
    lines = ["# WikiTrends V2 engineering metrics", ""]
    for key, value in data.items():
        title = key.replace("_", " ").capitalize()
        if isinstance(value, dict):
            lines.extend(["", f"## {title}", ""])
            fields = value
            if key == "job_evidence":
                fields = {**value, "jobs": f"{len(value['jobs'])} job records (details in JSON)"}
            for name, number in sorted(fields.items()):
                if isinstance(number, dict):
                    text = ", ".join(f"{k} = {v}" for k, v in sorted(number.items()))
                elif isinstance(number, list):
                    text = ", ".join(map(str, number)) or "None"
                else:
                    text = str(number) if number is not None else "Unavailable"
                lines.append(f"- **{name.replace('_', ' ')}**  {text}")
        elif isinstance(value, list):
            lines.extend(["", f"## {title}", "", *(f"- {note}" for note in value)])
        else:
            lines.append(f"- **{title}**  {value if value is not None else 'Unavailable'}")
    return "\n".join(lines) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog=(
            "Cache contains <snapshot-id>.json manifests without v2lake- prefix and bare SHA-256 "
            "blob filenames. Use fresh output paths outside the cache. No network access."
        ),
    )
    parser.add_argument("--parent-release")
    parser.add_argument("--child-release", required=True)
    parser.add_argument("--cache-dir", type=Path, required=True)
    parser.add_argument("--job-evidence", type=Path)
    parser.add_argument(
        "--junit-xml", type=Path, action="append", help="Repeat for multiple suites"
    )
    parser.add_argument(
        "--measurement-date", type=date.fromisoformat, default=datetime.now(UTC).date()
    )
    parser.add_argument("--out-json", type=Path, required=True)
    parser.add_argument("--out-md", type=Path, required=True)
    args = parser.parse_args(argv)
    args.cache_dir = args.cache_dir.resolve()
    outputs = [args.out_json.resolve(), args.out_md.resolve()]
    if len(set(outputs)) != len(outputs) or any(
        p.exists() or p.is_relative_to(args.cache_dir.resolve()) for p in outputs
    ):
        parser.error("Choose distinct new output files outside --cache-dir")
    try:
        report = measure(args)
        bodies = [
            json.dumps(report.model_dump(mode="json"), indent=2, sort_keys=True) + "\n",
            markdown(report),
        ]
        for path, body in zip(outputs, bodies, strict=True):
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("x", encoding="utf-8", newline="\n") as stream:
                stream.write(body)
    except ValidationError as exc:
        parser.error(f"Invalid offline evidence: {exc.errors(include_input=False)[0]['loc']}")
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        EOFError,
        zlib.error,
        ET.ParseError,
        duckdb.Error,
        WikiTrendsError,
    ) as exc:
        parser.error(f"Check offline cache, release tags and evidence paths: {exc}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
