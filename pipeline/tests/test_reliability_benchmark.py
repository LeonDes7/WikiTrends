import json
import runpy
from pathlib import Path


def test_offline_scenarios(tmp_path):
    script = Path(__file__).resolve().parents[1] / "benchmarks/bench_reliability.py"
    runpy.run_path(str(script))["main"](["--out", str(tmp_path)])
    report = json.loads((tmp_path / "reliability.json").read_bytes())
    assert report["schema_version"] == 1
    assert report["label"] in (tmp_path / "reliability.md").read_text(encoding="utf8")
    assert set(report["scenarios"]) == {
        "duplicate",
        "timeout",
        "repair",
        "burst",
        "drift",
        "upload",
        "optional",
        "incremental",
        "replay",
    }
    assert all(s["passed"] and s["elapsed_s"] > 0 for s in report["scenarios"].values())
    assert report["scenarios"]["timeout"]["timeout_status"] == "partial"
    assert report["scenarios"]["duplicate"]["duplicate_rows"] == 0
    assert report["scenarios"]["incremental"]["reused_bytes"] > 0
