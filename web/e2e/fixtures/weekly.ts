// Synthetic Spec 08/09 exports for isolated offline tests only.
import { mkdirSync, writeFileSync, mkdtempSync } from "node:fs";
import { join, dirname } from "node:path";
import { tmpdir } from "node:os";
export function syntheticBoard(start = "2026-12-14", count = 105, days = 6) {
  const dates = Array.from({ length: 7 }, (_, i) =>
    new Date(Date.parse(start) + i * 86400000).toISOString().slice(0, 10),
  );
  const week = {
    schema_version: 1,
    week_start: start,
    week_end: dates[6],
    status: days === 7 ? "complete" : "incomplete",
    observed_dates: dates.slice(0, days),
    missing_dates: dates.slice(days),
    delayed_dates: [],
    published_at: "2026-12-22T09:05:00Z",
    revision: days === 7 ? 1 : 2,
    leaderboard_count: count,
    run_id: "synthetic-preview",
    git_sha: "0000000000000000000000000000000000000000",
    left_censored: true,
    source: "top_api",
  };
  const records = Array.from({ length: count }, (_, i) => ({
    schema_version: 1,
    article_id: "Synthetic source " + (i + 1),
    page_id: i === 1 ? null : i + 1,
    canonical_title: i === 1 ? "" : "Synthetic " + (i + 1),
    resolution_status: i === 1 ? "unresolved" : "resolved",
    week_start: start,
    rank: i + 1,
    observed_views: 10000 - i,
    observed_days: days,
    best_daily_rank: i + 1,
    avg_daily_rank: i + 1.25,
    previous_rank: null,
    rank_delta: null,
    movement: "new",
    streak_weeks: 1,
    streak_censored: true,
    flags: [],
  }));
  return { schema_version: 1, week, records };
}
export const boards = [syntheticBoard("2026-11-30", 4, 7), syntheticBoard()];
export const syntheticIndex = {
  schema_version: 1,
  window_start: "2026-11-30",
  window_end: "2026-12-20",
  latest_week: "2026-12-14",
  withheld_weeks: ["2026-12-07"],
  weeks: boards.map(({ week: { schema_version, week_start, status, revision } }) => ({
    schema_version,
    week_start,
    status,
    revision,
    file: "weeks/" + week_start + "-r" + revision + ".json",
  })),
};
export function fixture() {
  const root = join(mkdtempSync(join(tmpdir(), "wt-synthetic-")), "v2lake-20000101T000000Z-000000");
  function write(name: string, data: unknown) {
    const file = join(root, "export", name);
    mkdirSync(dirname(file), { recursive: true });
    writeFileSync(file, JSON.stringify(data));
  }
  write("meta/weeks.json", syntheticIndex);
  syntheticIndex.weeks.forEach((entry, i) => write(entry.file, boards[i]));
  return root;
}
if (import.meta.main) console.log(fixture());
