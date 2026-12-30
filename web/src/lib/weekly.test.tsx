import { readFileSync, unlinkSync, rmSync } from "node:fs";
import { join, dirname } from "node:path";
import { renderToStaticMarkup as render } from "react-dom/server";
import { it, expect } from "vitest";
import { fixture, syntheticBoard, syntheticIndex } from "../../e2e/fixtures/weekly";
import { parseWeeklyIndex, parseBoard, parseLeader, parseWeek } from "./weeklyData";
import { readSnapshot } from "./weeklySnapshot";
import { weeklyEnabled } from "./weeklyFlag";
import { movement, number, coverage, published } from "./weeklyFormat";
import { articleLink, compareLink } from "./weeklyLinks";
import { selectWeek } from "./weeklySelect";
import WeekSelector from "../components/WeekSelector";
import WeeklyTable from "../components/WeeklyTable";
const index = parseWeeklyIndex(syntheticIndex);
const board = parseBoard(syntheticBoard());
const [first, second] = board.records;
if (!first || !second) throw Error("Missing fixture");
it("requires an explicit flag and a named restore and validates the full archive", () => {
  expect([undefined, "true", "0", "1"].map(weeklyEnabled)).toEqual([false, false, false, true]);
  expect(() => readSnapshot("lake-20261225T045839Z-f85fba")).toThrow();
  const path = fixture();
  try {
    const data = readSnapshot(path);
    expect(data.files.size).toBe(4);
    expect(data.files.get("meta/health.json")).toBe(JSON.stringify(data.health));
    expect(data.latest?.records.map((r) => r.article_id)).toEqual(
      board.records.map((r) => r.article_id),
    );
    expect(data.latest?.records[0]?.movement).toBe("unknown");
    unlinkSync(join(path, "export/weeks/2026-11-30-r1.json"));
    expect(() => readSnapshot(path)).toThrow("2026-11-30-r1");
  } finally {
    rmSync(dirname(path), { recursive: true });
  }
});
it("checks complete exporter shapes against each pinned V2 schema", () => {
  for (const [name, value, parse] of [
    ["index", index, parseWeeklyIndex],
    ["week", board.week, parseWeek],
    ["board", board, parseBoard],
    ["leaderboard", first, parseLeader],
  ] as const) {
    const schema = JSON.parse(readFileSync("../schemas/v2/" + name + ".schema.json", "utf8"));
    expect(Object.keys(value).sort()).toEqual(Object.keys(schema.properties).sort());
    expect(parse(value)).toEqual(value);
    for (const key of Object.keys(value))
      expect(() => parse({ ...value, [key]: undefined })).toThrow();
    expect(() => parse({ ...value, extra: true })).toThrow();
    expect(() => parse({ ...value, schema_version: 2 })).toThrow();
  }
});
it("rejects unsafe filenames, invalid periods, inconsistent ranks and excess records", () => {
  for (const weeks of [
    [{ ...index.weeks[0], file: "../evil" }],
    Array(55).fill(index.weeks[1]),
    [{ ...index.weeks[1], extra: true }],
  ]) {
    expect(() => parseWeeklyIndex({ ...index, weeks })).toThrow();
  }
  for (const patch of [
    { week_start: "2026-02-30" },
    { status: "complete" },
    { revision: 0 },
    { missing_dates: [] },
    { published_at: null },
    { week_end: "2026-12-21" },
  ])
    expect(() => parseWeek({ ...board.week, ...patch })).toThrow();
  for (const patch of [
    { rank: 0 },
    { rank: 1001 },
    { rank: 2.3 },
    { observed_views: -1 },
    { avg_daily_rank: Infinity },
    { observed_days: 8 },
    { movement: "up" },
    { canonical_title: "" },
  ])
    expect(() => parseLeader({ ...first, ...patch })).toThrow();
  expect(() => parseBoard(board, index.weeks[0])).toThrow();
  expect(() => parseBoard({ ...board, records: [...board.records].reverse() })).toThrow();
  expect(() => parseBoard(syntheticBoard(undefined, 1001))).toThrow();
});
it("keeps stored order across sizes and coverage variants", () => {
  for (const count of [1, 3, 99, 100, 101, 1000]) {
    const current = parseBoard(syntheticBoard(undefined, count, 5 + (count % 3)));
    const html = render(<WeeklyTable board={current} />);
    expect(html.match(/scope="row"/g)).toHaveLength(Math.min(100, count));
    expect(html.includes("Next page")).toBe(count > 100);
    expect(html).not.toContain("Synthetic 101");
    if (count >= 3)
      expect(html.indexOf("Synthetic 1")).toBeLessThan(html.indexOf("Synthetic source 2"));
  }
});
it("links source titles individually and compares only distinct resolved titles", () => {
  expect(articleLink(second)).toBe("/article/?titles=Synthetic+source+2");
  expect(render(<WeeklyTable board={board} />)).toContain(
    'href="/article/?titles=Synthetic+source+2"',
  );
  expect(articleLink({ ...first, canonical_title: "A/B & C?" })).toBe(
    "/article/?titles=A%2FB+%26+C%3F",
  );
  expect(compareLink([first, second])).toBeNull();
  expect(compareLink([first, ...board.records])).toBe(
    "/article/?titles=Synthetic+1%7CSynthetic+3%7CSynthetic+4&range=30d",
  );
});
it("shows all weeks newest first, skipping withheld dates", () => {
  const current = board.week.week_start;
  expect(selectWeek(index.weeks, current)).toEqual({
    previous: "2026-11-30",
    next: undefined,
    weeks: [current, "2026-11-30"],
  });
  const html = render(<WeekSelector entries={index.weeks} current="2026-11-30" />);
  expect(html).toContain("Published week");
  expect(html).not.toContain("<a ");
  expect(html).not.toContain("Previous week");
  expect(html).not.toContain("2026-12-07");
  expect(coverage(board.week)).toContain("6 of 7");
});
it("formats dates and directional movement without relying on color", () => {
  expect(coverage(board.week)).toBe("6 of 7 days observed");
  expect(published(board.week)).toBe("2026-12-22 09:05 UTC");
  expect(number.format(10000)).toBe("10,000");
  expect(movement({ ...first, movement: "falling", rank_delta: -3 })).toBe("↓ Falling 3");
  expect(movement({ ...first, movement: "rising", rank_delta: 2 })).toBe("↑ Rising 2");
  expect(movement(first)).toBe("New");
});

it("finds the largest gain beyond page one and distinguishes unavailable movement", () => {
  const full = parseBoard(syntheticBoard());
  const last = full.records.at(-1);
  if (!last) throw Error("Missing last row");
  Object.assign(last, { movement: "rising", rank_delta: 37, previous_rank: 142 });
  const html = render(<WeeklyTable board={full} />);
  expect(html).toContain("Synthetic 105");
  expect(html).toContain("↑ 37 positions");
  expect(html).toContain(">104</strong>");
  for (const row of full.records) row.movement = "unknown";
  const limited = render(<WeeklyTable board={full} />);
  expect(limited).toContain("Limited rank history");
  expect(limited).not.toContain(">0</strong>");
});

it("keeps the champion badge attached to the official rank and explains shared awards", () => {
  if (!first) throw Error("Missing champion");
  const champion = { ...first, rank: 1, streak_weeks: 52, rank_delta: 110 };
  const html = render(<WeeklyTable board={{ ...board, records: [champion] }} />);
  expect(html).toContain(
    "Champion · Ranked #1 / Legendary · 52+ consecutive weeks / Skyrocket · Up 100+ positions",
  );
});
