"""V2-only entry point, independent of the V1 CLI."""

import argparse
import json
from dataclasses import asdict
from datetime import date

from wikitrends.errors import WikiTrendsError

from .backfill import run
from .settings import ROOT, enabled


def main() -> int:
    parser = argparse.ArgumentParser(prog="wikitrends weekly")
    parser.add_argument("command", choices=["collect", "rank", "publish", "backfill"])
    parser.add_argument("--week", type=date.fromisoformat)
    parser.add_argument("--refresh", action="store_true")
    parser.add_argument("--revise", action="store_true")
    args = parser.parse_args()
    if not enabled():
        parser.error("v2.enabled is false")
    if (args.refresh or args.revise) and not args.week:
        parser.error("Specify --week for revisions or refresh")
    try:
        result = run(
            ROOT / ".cache/weekly-v2",
            args.command,
            start=args.week,
            refresh=args.refresh,
            revise=args.revise,
        )
    except WikiTrendsError as error:
        print(error)
        return error.exit_code
    except ValueError as error:
        parser.error(str(error))
    print(json.dumps(asdict(result)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
