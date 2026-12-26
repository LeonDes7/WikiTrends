import { describe, expect, it } from "vitest";
import { decide } from "../../scripts/pages-gate";
import { syntheticBoard } from "../../e2e/fixtures/weekly";
import { parseWeeklyIndex, type Entry } from "./weeklyData";

const sha = "b".repeat(40);
const run = "20261228T120000Z-123456";
function archive(delta = 0) {
  const weeks = Array.from({ length: 54 }, (_, i) => {
    const start = new Date(Date.parse("2026-12-14") + (delta + i - 53) * 604800000)
      .toISOString()
      .slice(0, 10);
    return {
      week_start: start,
      revision: 1,
      status: "complete",
      schema_version: 1,
      file: "weeks/" + start + "-r1.json",
    };
  });
  return parseWeeklyIndex({
    schema_version: 1,
    weeks,
    window_start: weeks[0]?.week_start,
    window_end: new Date(Date.parse("2026-12-20") + delta * 604800000).toISOString().slice(0, 10),
    latest_week: weeks.at(-1)?.week_start,
    withheld_weeks: [],
  });
}
function build(e: Entry) {
  const b = syntheticBoard(e.week_start, 3, e.status === "complete" ? 7 : 6);
  return { ...b, week: { ...b.week, revision: e.revision, run_id: run, git_sha: sha } };
}
const remote = async (e: Entry) => build(e);
function revised() {
  const index = archive();
  const entry = index.weeks.at(-1);
  if (!entry) throw Error();
  entry.revision++;
  entry.file = entry.file.replace("r1", "r2");
  return index;
}
describe("production publication decision", () => {
  it("permits the next complete week, skips duplicate delivery and preserves manual code rollouts", async () => {
    const next = archive(1);
    expect(await decide(next, archive(), build, remote, run, sha, sha)).toBe(true);
    expect(await decide(next, next, build, remote, run, sha, "old")).toBe(false);
    expect(await decide(next, next, build, remote, "", sha, sha)).toBe(false);
    expect(await decide(next, next, build, remote, "", sha, "old")).toBe(true);
  });
  it("compares revised public content without run or revision metadata", async () => {
    expect(await decide(revised(), archive(), build, remote, run, sha, sha)).toBe(false);
    expect(
      await decide(
        revised(),
        archive(),
        (e) => {
          const b = build(e);
          const first = b.records[0];
          if (first) first.observed_views += 1;
          return b;
        },
        remote,
        run,
        sha,
        sha,
      ),
    ).toBe(true);
  });
  it("retains unchanged historical incomplete weeks", async () => {
    const active = archive(),
      next = archive(1);
    for (const e of [active.weeks[2], next.weeks[1]]) if (e) e.status = "incomplete";
    expect(await decide(next, active, build, remote, run, sha, sha)).toBe(true);
  });
  it("blocks missing or regressed weeks, coverage downgrades and untrusted data", async () => {
    const short = archive(1);
    short.weeks.shift();
    const partial = archive(1);
    const last = partial.weeks.at(-1);
    if (last) last.status = "incomplete";
    for (const bad of [short, partial, archive(-1), archive(2)])
      await expect(decide(bad, archive(), build, remote, run, sha, sha)).rejects.toThrow();
    await expect(decide(archive(), revised(), build, remote, run, sha, sha)).rejects.toThrow(
      /regression/,
    );
    await expect(decide(archive(1), archive(), build, remote, "other", sha, sha)).rejects.toThrow(
      /run/,
    );
    await expect(decide(archive(1), archive(), build, remote, run, "other", sha)).rejects.toThrow(
      /SHA/,
    );
  });
  it("fails closed on malformed, empty or unfiltered output and unavailable comparisons", async () => {
    for (const kind of ["rank", "empty", "excluded"])
      await expect(
        decide(
          archive(1),
          archive(),
          (e) => {
            const b = build(e);
            const first = b.records[0];
            if (first && kind === "rank") first.rank = 2;
            if (first && kind === "excluded") first.canonical_title = ".xxx";
            if (kind === "empty") {
              b.records = [];
              b.week.leaderboard_count = 0;
            }
            return b;
          },
          remote,
          run,
          sha,
          sha,
        ),
      ).rejects.toThrow();
    await expect(
      decide(
        revised(),
        archive(),
        build,
        async () => {
          throw Error("offline");
        },
        run,
        sha,
        sha,
      ),
    ).rejects.toThrow(/offline/);
  });
});
