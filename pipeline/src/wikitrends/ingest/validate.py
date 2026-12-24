"""Validation operates on staging files. Only accepted extracts replace working data."""

from collections import Counter
from collections.abc import Sequence
from datetime import date
from pathlib import Path
from statistics import median

import yaml

from wikitrends.bronze.writer import BronzeWriter
from wikitrends.config import IngestSettings
from wikitrends.ops.dq_results import DqResult
from wikitrends.runctx import utcnow
from wikitrends.sources.contracts import DumpProvenance, ExtractRow, check_day

WEEK = 7
TOTAL_TOLERANCE = 0.01


def anomalies(path: Path) -> set[tuple[str, date]]:
    if not path.is_file():
        return set()
    return {
        (a["project"], date.fromisoformat(str(a["date"])))
        for a in yaml.safe_load(path.read_text(encoding="utf-8"))["anomalies"] or []
    }


def validate(
    rows: Sequence[ExtractRow],
    meta: DumpProvenance,
    project: str,
    day: date,
    *,
    settings: IngestSettings,
    prior: Sequence[DumpProvenance] = (),
    aggregate: int | None = None,
    known: bool = False,
) -> list[DqResult]:
    results: list[DqResult] = []

    def report(
        name: str,
        passed: bool,
        value: float | None,
        threshold: float | None,
        subject: str = "dump",
        *,
        severity: str = "error",
    ) -> None:
        results.append(
            DqResult(
                meta.run_id,
                utcnow(),
                name,
                project,
                day,
                subject,
                severity,
                passed,
                value,
                threshold,
                "",
            )
        )

    total = meta.rows_project_total
    invalid = meta.rows_malformed + meta.rows_bad_utf8 + meta.rows_hourly_mismatch
    report("structure", total > 0 and invalid * 1000 <= total, invalid / max(total, 1), 0.001)
    try:
        check_day(day)
        valid = all(
            r.date == day
            and r.project == project
            and type(r.daily_total) is int
            and r.daily_total >= 0
            for r in rows
        )
    except ValueError:
        valid = False
    report("identity", valid, None, None)
    if not known and len(prior) >= WEEK:
        for metric in ("rows_project_total", "views_user_total"):
            baseline = median(getattr(p, metric) for p in prior[-WEEK:])
            delta = abs(getattr(meta, metric) - baseline) / max(baseline, 1)
            report(metric, delta <= settings.volume_tolerance, delta, settings.volume_tolerance)
    if aggregate is not None:
        delta = abs(meta.views_user_total - aggregate) / max(aggregate, 1)
        report(
            "aggregate",
            delta <= TOTAL_TOLERANCE,
            delta,
            0.01,
            severity="error" if settings.totals_confirmed else "warning",
        )
    by_title: Counter[str] = Counter()
    for r in rows:
        by_title[r.title_key] += r.daily_total
    for title, views in by_title.items():
        share = views / max(meta.views_user_total, 1)
        if share > settings.single_title_share_flag:
            report(
                "spike", False, share, settings.single_title_share_flag, title, severity="warning"
            )
    return results


def accept(
    writer: BronzeWriter,
    project: str,
    day: date,
    path: Path,
    meta: DumpProvenance,
    *,
    results: Sequence[DqResult],
) -> bool:
    if any(not r.passed and r.severity == "error" for r in results):
        key = f"bronze/rejected/dump_daily/run={writer.run_id}/project={project}/date={day}"
        writer.lake.write_file(key + "/extract.parquet", path)
        writer.lake.write_bytes(key + "/_source.json", meta.model_dump_json().encode())
        return False
    writer.write_extract(project, day, path, meta)
    return True
