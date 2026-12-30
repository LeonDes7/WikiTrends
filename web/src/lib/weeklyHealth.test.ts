import { it, expect } from "vitest";
import { mkdirSync, mkdtempSync, realpathSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { buildHealth } from "./weeklyHealth";
import { stale } from "./weeklyAge";
import type { Board } from "./weeklyData";
function build(body?: string) {
  const root = realpathSync(mkdtempSync(join(tmpdir(), "health-")));
  try {
    mkdirSync(join(root, "ops"));
    if (body !== undefined) writeFileSync(join(root, "ops", "telemetry_ledger.json"), body);
    const board = {
      records: [{}],
      week: {
        week_start: "2026-12-14",
        status: "incomplete",
        revision: 2,
        observed_dates: Array(6),
        missing_dates: ["2026-12-20"],
        published_at: "2026-12-21T00:00:00Z",
      },
    } as Board;
    return buildHealth(root, [board], 1, board);
  } finally {
    rmSync(root, { recursive: true });
  }
}
it("keeps published coverage separate from withheld and private fields", () => {
  const runs = Array.from({ length: 200 }, (_, i) => ({
    at: new Date(i * 1000).toISOString(),
    run_id: "PRIVATE",
    token: "PRIVATE",
    publication_status: i ? "published" : "partial",
    retries: i,
    warnings: ["PRIVATE"],
    blocking_checks: { PRIVATE: "pass" },
    stage_seconds: { PRIVATE: 1, collect: 2 },
  })).reverse();
  const h = build(JSON.stringify({ schema_version: 1, runs }));
  expect(h).toMatchObject({
    source_mode: "ledger_and_snapshot",
    total_weeks: 2,
    record_count: 1,
    partial: 1,
    revised: 1,
    stored_days: 6,
    expected_days: 7,
    telemetry: {
      run_count: 200,
      published: 199,
      partial: 1,
      blocking_passed: 200,
      warnings_count: 200,
      latest_stage_seconds: { collect: 2 },
    },
  });
  expect(h.telemetry?.history).toHaveLength(52);
  expect(h.telemetry?.history[0]?.retries).toBe(148);
  expect(JSON.stringify(h)).not.toContain("PRIVATE");
  expect(Buffer.byteLength(JSON.stringify(h))).toBeLessThan(65536);
});
it("supports pre-telemetry releases", () =>
  expect(build()).toMatchObject({ source_mode: "snapshot_only", telemetry: null }));
it.each(["PRIVATE{", '{"schema_version":1,"runs":[{}]}'])("degrades safely for %s", (body) => {
  const h = build(body);
  expect(h).toMatchObject({ source_mode: "ledger_degraded", telemetry: null });
  expect(JSON.stringify(h)).not.toContain("PRIVATE");
});
it.each([7.9, 8, 8.1])("applies strict eight day boundary at %d", (days) =>
  expect(stale(new Date(0).toISOString(), days * 86400000)).toBe(days > 8),
);
