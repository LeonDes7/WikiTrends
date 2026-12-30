import { readFileSync, realpathSync, statSync } from "node:fs";
import { join } from "node:path";
import type { Board } from "./weeklyData";

function object(value: unknown) {
  if (!value || typeof value !== "object" || Array.isArray(value)) throw Error();
  return value as Record<string, unknown>;
}
function count(n: unknown) {
  if (typeof n !== "number" || !Number.isSafeInteger(n) || n < 0) throw Error();
  return n;
}
function checkpoint(value: unknown) {
  const r = object(value);
  const status = r.publication_status ?? "unknown";
  if (status !== "published" && status !== "partial" && status !== "unknown") throw Error();
  if (
    typeof r.at !== "string" ||
    !/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?(?:Z|[+-]\d\d:\d\d)$/.test(r.at) ||
    !Array.isArray(r.warnings)
  )
    throw Error();
  const stages = object(r.stage_seconds);
  const stage_seconds: Record<string, number> = {};
  for (const key of [
    "restore",
    "quality",
    "collect",
    "clean_rank",
    "resolve",
    "publish",
    "telemetry_export",
  ]) {
    const n = stages[key];
    if (n === undefined) continue;
    if (typeof n !== "number" || !Number.isFinite(n) || n < 0) throw Error();
    stage_seconds[key] = n;
  }
  const checks = Object.values(object(r.blocking_checks));
  if (checks.some((c) => c !== "pass" && c !== "fail")) throw Error();
  return {
    at: new Date(r.at).toISOString(),
    status,
    retries: count(r.retries),
    stage_seconds,
    checks,
    warnings: r.warnings.length,
  };
}
function readLedger(root: string) {
  const path = join(root, "ops", "telemetry_ledger.json");
  try {
    const stat = statSync(path, { throwIfNoEntry: false });
    if (!stat)
      return {
        source_mode: "snapshot_only",
        telemetry_status: "No checkpoint ledger in this snapshot.",
        telemetry: null,
      } as const;
    if (!stat.isFile() || stat.size > 262144 || realpathSync(path) !== path) throw Error();
    const ledger = object(JSON.parse(readFileSync(path, "utf8")));
    if (ledger.schema_version !== 1 || !Array.isArray(ledger.runs) || ledger.runs.length > 200)
      throw Error();
    const runs = ledger.runs.map(checkpoint).sort((a, b) => a.at.localeCompare(b.at));
    const latest = runs.at(-1);
    if (!latest)
      return {
        source_mode: "ledger_and_snapshot",
        telemetry_status: "Pending next published run",
        telemetry: null,
      } as const;
    const checks = runs.flatMap((r) => r.checks);
    const published = runs.filter((r) => r.status === "published").length;
    // Publication is recorded before final job outcome. Private run logs are never inputs.
    return {
      source_mode: "ledger_and_snapshot",
      telemetry_status: "Published checkpoints only",
      telemetry: {
        run_count: runs.length,
        published,
        partial: runs.filter((r) => r.status === "partial").length,
        unknown: runs.filter((r) => r.status === "unknown").length,
        successful_runs: null,
        retries: count(runs.reduce((s, r) => s + r.retries, 0)),
        http_429: null,
        http_5xx: null,
        files_reused: null,
        bytes_reused: null,
        blocking_passed: checks.filter((c) => c === "pass").length,
        blocking_failed: checks.filter((c) => c === "fail").length,
        warnings_count: runs.reduce((s, r) => s + r.warnings, 0),
        latest_stage_seconds: latest.stage_seconds,
        history: runs.slice(-52).map(({ at, status, retries }) => ({ at, status, retries })),
      },
    } as const;
  } catch {
    return {
      source_mode: "ledger_degraded",
      telemetry_status: "Checkpoint ledger unreadable. Historical metrics unavailable.",
      telemetry: null,
    } as const;
  }
}
export function buildHealth(root: string, boards: Board[], withheld: number, latest?: Board) {
  const stored_days = boards.reduce((s, b) => s + b.week.observed_dates.length, 0);
  const expected_days = boards.length * 7;
  const missing = boards.flatMap((b) => b.week.missing_dates).sort();
  return {
    schema_version: 1,
    as_of_published_at: latest ? new Date(latest.week.published_at).toISOString() : null,
    latest_week: latest?.week.week_start ?? null,
    latest_status: latest?.week.status ?? null,
    stale_after_days: 8,
    published: boards.length,
    revised: boards.filter((b) => b.week.revision > 1).length,
    partial: boards.filter((b) => b.week.status === "incomplete").length,
    withheld,
    total_weeks: boards.length + withheld,
    record_count: boards.reduce((s, b) => s + b.records.length, 0),
    stored_days,
    expected_days,
    missing_dates: missing.slice(-366),
    missing_count: missing.length,
    coverage_pct: expected_days ? (100 * stored_days) / expected_days : null,
    ...readLedger(root),
  };
}
