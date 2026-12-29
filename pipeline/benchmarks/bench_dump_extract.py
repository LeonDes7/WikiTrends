"""Manual benchmark. Requires explicit live opt-in after owner decisions."""

import argparse
import json
import os
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from wikitrends.config import load_settings
from wikitrends.ops.metrics import peak_rss_bytes
from wikitrends.runctx import new_run_id
from wikitrends.sources import dumps


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--date", required=True, type=date.fromisoformat)
    day = parser.parse_args().date
    if os.getenv("WIKITRENDS_LIVE") != "1" or not os.getenv("WIKITRENDS_USER_AGENT__CONTACT"):
        parser.error("requires explicit live opt-in and a working contact")
    settings = load_settings()
    with TemporaryDirectory() as scratch, dumps.WikimediaClient(settings) as client:
        start = perf_counter()
        with dumps.download_day(client, day) as data:
            if not data:
                parser.error("not_available")
            downloaded = perf_counter()
            for _ in dumps.decompress(data.path):
                pass
            decoded = perf_counter()
            output = Path(scratch) / "extract.parquet"
            _, stats = dumps.extract_day(
                data,
                day,
                "en.wikipedia",
                set(),
                output,
                settings=settings.ingest,
                run_id=new_run_id(),
                namespaces={"Talk", "User", "Special"},
            )
            print(
                json.dumps(
                    {
                        "download_s": downloaded - start,
                        "decompress_s": decoded - downloaded,
                        "rows": stats.rows_project_total,
                        "extract_bytes": output.stat().st_size,
                        "peak_rss_bytes": peak_rss_bytes(),
                    }
                )
            )


if __name__ == "__main__":
    main()
