"""Run an isolated, synthetic 54-week publication with simulated HTTP pacing."""

import json
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from tests.fakes.weekly import Weekly
from tests.test_weekly import execute


def main() -> None:
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        start = perf_counter()
        execute(root, Weekly(), "backfill")
        elapsed = perf_counter() - start
        info = json.loads(next((root / "ops/runs").glob("*.json")).read_text())
        info["simulated_seconds"] = info.pop("duration_s")
        info["wall_seconds"] = elapsed
        print(f"# Spec 08 offline benchmark {datetime.now(UTC).date()}")
        print("Command from pipeline/ `python -m tests.weekly_benchmark`")
        print("Synthetic data, 900 rows per day, simulated network pacing. Peak RSS is sampled.")
        print("\n```json\n" + json.dumps(info, indent=2) + "\n```")


if __name__ == "__main__":
    main()
