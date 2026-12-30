"""Offline fault injection. From pipeline/ run python benchmarks/bench_reliability.py --out DIR."""

import argparse
import gzip
import json
import sys
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch

import duckdb
import httpx

from wikitrends.lake.local import LocalLake
from wikitrends.weekly import backfill, telemetry
from wikitrends.weekly.operations import handoff
from wikitrends.weekly.plan import WEEK
from wikitrends.weekly.settings import store
from wikitrends.weekly.verify import verify

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tests.fakes.weekly import Weekly
from tests.test_weekly import NOW, START, Clock, execute

LABEL = "Controlled Synthetic Benchmark — NOT Production Reliability SLA"
FIRST = START - WEEK
RUN = "20250206T120000Z-abcdef"


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def restored(root, sid=None):
    lake = LocalLake(root / "read" / (sid or store(root).latest_valid().snapshot_id))
    store(root).restore(lake, snapshot_id=sid)
    return lake


def analytical(lake):
    """Compare actual analytical values. Ignore run provenance, timestamps and ops files."""
    index, boards = verify(lake)
    bronze = {}
    for key in lake.iter_keys("bronze/"):
        record = json.loads(gzip.decompress(lake.read_bytes(key)))
        bronze[key] = (record["date"], record["status"], record["payload"])
    with duckdb.connect(config={"threads": 1}) as db:
        silver = db.execute(
            "select * exclude(source_run_id) from read_parquet(?) order by date,title_key",
            [[str(lake.path(k)) for k in lake.iter_keys("silver/") if k.endswith(".parquet")]],
        ).fetchall()
    for board in boards.values():
        board.week.published_at = None
        board.week.run_id = ""
    # verify() already requires exact Gold Parquet / board and Silver JSON parity.
    return bronze, silver, boards, index


def elapsed(start):
    return round(perf_counter() - start, 6)


def rebuild(root):
    start = perf_counter()
    with patch.object(backfill, "window", return_value=[FIRST, START]):
        counts = execute(root, Weekly(), "backfill")
    return elapsed(start), counts.bytes_published


def duplicate(root, expected):
    target = store(root)
    prior = target.latest_valid()
    counts = execute(root, Weekly(), "weekly", scheduled=True)
    same = target.latest_valid() == prior
    lake = restored(root)
    actual = analytical(lake)
    dup = len(actual[1]) - len({(r[0], r[1]) for r in actual[1]})
    normal = target.publish(lake, run_id=RUN, git_sha="synthetic")
    forced = target.publish(lake, run_id=RUN, git_sha="synthetic", force=True)
    require(
        same
        and not counts.weeks_published
        and actual == expected
        and not dup
        and not normal.created
        and forced.created
        and not forced.bytes_uploaded,
        "idempotency",
    )
    return {
        "duplicate_rows": dup,
        "equivalent": actual == expected,
        "noop_created": normal.created,
        "forced_created": forced.created,
        "forced_blob_bytes": forced.bytes_uploaded,
    }


def interrupted(root, expected):
    clock = Clock()
    fake = Weekly()

    def delay(request):
        response = fake(request)
        if request.url.path.endswith("/" + START.strftime("%Y/%m/%d")):
            clock.t += backfill.PROFILE.max_runtime_minutes * 60
        return response

    with patch.object(backfill, "window", return_value=[FIRST, START]):
        partial = backfill.run(
            root,
            "backfill",
            now=NOW,
            transport=httpx.MockTransport(delay),
            clock=clock,
            sleep=clock.sleep,
        )
        ledger = telemetry.Ledger.model_validate_json(restored(root).read_bytes(telemetry.LEDGER))
        status = ledger.runs[-1].publication_status
        require(partial.reason == "time_limit" and status == "partial", "timeout checkpoint")
        started = perf_counter()
        resumed = execute(root, fake, "backfill")
        recovery = elapsed(started)
    same = analytical(restored(root)) == expected
    require(same and resumed.reason == "complete", "resume mismatch")
    return {
        "timeout_status": status,
        "resume_s": recovery,
        "requests_on_resume": resumed.top_requests,
        "equivalent": same,
    }


def repair(root):
    execute(root, Weekly(), "weekly", start=FIRST)
    fake = Weekly()
    fake.responses[str(START)] = [404] * 3
    incomplete = execute(root, fake, "weekly")
    target = store(root)
    sid = target.latest_valid().snapshot_id
    lake = restored(root, sid)
    prior = lake.read_bytes(f"gold/v2_weeks/{FIRST}.parquet")
    start = perf_counter()
    fixed = execute(root, fake, "weekly", scheduled=True)
    recovery = elapsed(start)
    current = restored(root)
    same = prior == current.read_bytes(f"gold/v2_weeks/{FIRST}.parquet")
    old = verify(lake)[1][START].week
    new = verify(current)[1][START].week
    require(
        same
        and old.missing_dates == [START]
        and not new.missing_dates
        and new.revision == old.revision + 1
        and fixed.recovered_dates == [str(START)],
        "repair",
    )
    return {
        "missing": incomplete.days_missing,
        "recovered": len(fixed.recovered_dates),
        "prior_unchanged": same,
        "repair_s": recovery,
    }


def burst(root):
    fake = Weekly()
    errors = [429, 503]
    fake.responses[str(START)] = errors.copy()
    clock = Clock()
    waits = []

    def sleep(delay):
        waits.append(delay)
        clock.sleep(delay)

    counts = backfill.run(
        root, "weekly", now=NOW, clock=clock, sleep=sleep, transport=httpx.MockTransport(fake)
    )
    require(
        counts.top_retries == len(errors)
        and counts.retry_recoveries == 1
        and counts.days_stored == WEEK.days
        and counts.http_429 == counts.http_5xx == 1
        and waits,
        "retry burst",
    )
    return {
        "retries": counts.top_retries,
        "recovered": counts.retry_recoveries,
        "pacing_calls": len(waits),
        "simulated_wait_s": round(sum(waits), 3),
        "post_429_waits": counts.rate_limit_backoffs,
    }


def drift(root):
    execute(root, Weekly(), "weekly", start=FIRST)
    target = store(root)
    previous = target.latest_valid()
    fake = Weekly()
    fake.responses[str(START)] = [404] * 3

    def changed(request):
        if request.url.path.endswith((START + timedelta(days=1)).strftime("%Y/%m/%d")):
            return httpx.Response(200, json={"renamed_items": []})
        return fake(request)

    counts = execute(root, changed, "weekly", scheduled=True)
    original = restored(root, previous.snapshot_id)
    current = restored(root)
    same = verify(original)[1] == verify(current)[1]
    require(
        same and counts.days_missing == counts.days_rejected == 1 and not counts.weeks_published,
        "schema drift",
    )
    return {
        "rejected": counts.days_rejected,
        "missing": counts.days_missing,
        "boards_preserved": same,
    }


def failed_upload(root):
    execute(root, Weekly(), "weekly")
    target = store(root)
    previous = target.latest_valid()
    lake = restored(root)
    lake.write_bytes("ops/fault.json", b"{}")
    for obj, method in [(target.backend, "upload_asset"), (target, "_verify_release")]:
        with patch.object(obj, method, side_effect=OSError(method)):
            try:
                target.publish(lake, run_id=RUN, git_sha="synthetic")
            except OSError as exc:
                require(str(exc) == method, "unexpected failure")
            else:
                raise RuntimeError(f"{method} unexpectedly succeeded")
        require(target.latest_valid() == previous, "latest changed")
    return {"previous_latest_active": target.latest_valid() == previous, "faults": 2}


def optional(root):
    with (
        patch.object(telemetry, "append", side_effect=OSError("injected ledger")),
        patch.object(backfill.Session, "report", side_effect=OSError("injected telemetry")),
        patch.object(telemetry.LOG, "warning") as warnings,
    ):
        counts = execute(root, Weekly(), "weekly", scheduled=True)
    control = json.loads(next((root / "ops/handoff").glob("*.json")).read_bytes())
    result = handoff(root, counts.weeks_published, control["git_sha"], legacy=False)
    codes = [call.args[1] for call in warnings.call_args_list]
    require(
        result["source_run"] == control["run_id"]
        and "ledger_unavailable" in codes
        and "telemetry_export_failed" in codes,
        "optional reports blocked handoff",
    )
    return {"handoff": bool(result), "warning_count": len(codes)}


def incremental(root, expected, full_s, full_bytes):
    execute(root, Weekly(), "weekly", start=FIRST)
    target = store(root)
    old = target.read_manifest(target.latest_valid())
    start = perf_counter()
    counts = execute(root, Weekly(), "weekly", start=START)
    seconds = elapsed(start)
    new = target.read_manifest(target.latest_valid())
    before = {(f.path, f.sha256) for f in old.files}
    same = [f for f in new.files if (f.path, f.sha256) in before]
    equivalent = analytical(restored(root)) == expected
    require(equivalent and same and counts.bytes_published < full_bytes, "incremental mismatch")
    return {
        "incremental_s": seconds,
        "full_s": full_s,
        "incremental_bytes": counts.bytes_published,
        "full_bytes": full_bytes,
        "reused_files": len(same),
        "reused_bytes": sum(f.bytes for f in same),
        "equivalent": equivalent,
    }


def replay(root, expected):
    rebuild(root)
    actual = analytical(restored(root))
    results = {
        name: a == b
        for name, a, b in zip(
            ("bronze", "silver", "gold_boards", "index"), actual, expected, strict=True
        )
    }
    require(all(results.values()), "replay mismatch")
    return results


def benchmark():
    started = perf_counter()
    results = {}
    with TemporaryDirectory() as tmp:
        base = Path(tmp)
        full = base / "full"
        seconds, size = rebuild(full)
        expected = analytical(restored(full))
        scenarios = {
            "duplicate": lambda: duplicate(full, expected),
            "timeout": lambda: interrupted(base / "timeout", expected),
            "repair": lambda: repair(base / "repair"),
            "burst": lambda: burst(base / "burst"),
            "drift": lambda: drift(base / "drift"),
            "upload": lambda: failed_upload(base / "upload"),
            "optional": lambda: optional(base / "optional"),
            "incremental": lambda: incremental(base / "incremental", expected, seconds, size),
            "replay": lambda: replay(base / "replay", expected),
        }
        for name, scenario in scenarios.items():
            start = perf_counter()
            values = scenario()
            results[name] = {"passed": True, "elapsed_s": elapsed(start), **values}
    return {
        "schema_version": 1,
        "label": LABEL,
        "wall_seconds": elapsed(started),
        "scope": "Two synthetic weeks, 900 daily rows. Simulated HTTP pacing. "
        "Blob bytes include the ledger and exclude manifests. "
        "Equivalence ignores operational history and run provenance.",
        "scenarios": results,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    out = parser.parse_args(argv).out
    report = benchmark()
    out.mkdir(parents=True, exist_ok=True)
    lines = [
        f"# {LABEL}",
        "",
        report["scope"],
        "",
        f"Wall time {report['wall_seconds']} seconds",
        "",
    ]
    for name, row in report["scenarios"].items():
        lines.append(f"- **{name}**  " + ", ".join(f"{k} = {v}" for k, v in row.items()))
    for file, text in [
        ("reliability.json", json.dumps(report, indent=2)),
        ("reliability.md", "\n".join(lines)),
    ]:
        with (out / file).open("x", encoding="utf8", newline="\n") as stream:
            stream.write(text + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
