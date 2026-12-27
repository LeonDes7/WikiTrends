// Runs inside the Pages concurrency lock, after the verified V2 build.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { isDeepStrictEqual } from "node:util";
import { parseBoard, parseWeeklyIndex, type Board, type Entry } from "../src/lib/weeklyData.ts";
import { exclusion } from "../src/lib/audience.ts";

type Archive = ReturnType<typeof parseWeeklyIndex>;
const weekMs = 7 * 86400000;
function ordered(index: Archive) {
  const weeks = index.weeks.slice().sort((a, b) => a.week_start.localeCompare(b.week_start));
  const last = weeks.at(-1);
  assert(
    last && weeks.length === 54 && index.withheld_weeks.length === 0,
    "Expected a full published archive",
  );
  assert.equal(index.window_start, weeks[0]?.week_start);
  assert.equal(
    index.window_end,
    new Date(Date.parse(last.week_start) + 6 * 86400000).toISOString().slice(0, 10),
  );
  for (const [i, e] of weeks.entries()) {
    assert.equal(
      Date.parse(last.week_start) - Date.parse(e.week_start),
      (weeks.length - 1 - i) * weekMs,
      "Non-contiguous archive",
    );
  }
  return weeks;
}
function content({ week, records }: Board) {
  // Publishing timestamps, run IDs, revisions and build SHAs alone are not data changes.
  return {
    records,
    observed: week.observed_dates,
    missing: week.missing_dates,
    delayed: week.delayed_dates,
    status: week.status,
    left: week.left_censored,
    source: week.source,
  };
}

export async function decide(
  candidate: Archive,
  active: Archive,
  local: (entry: Entry) => unknown,
  remote: (entry: Entry) => Promise<unknown>,
  sourceRun: string,
  sha: string,
  activeSha: string,
) {
  const next = ordered(candidate);
  const current = ordered(active);
  const prior = new Map(current.map((e) => [e.week_start, e]));
  const advance = Date.parse(candidate.latest_week ?? "") - Date.parse(active.latest_week ?? "");
  assert(advance === 0 || advance === weekMs, "Stale archive or skipped publication");
  let changed = false;
  for (const entry of next) {
    const board = parseBoard(local(entry), entry);
    assert(board.records.length > 0, "Empty leaderboard");
    for (const row of board.records)
      assert(
        !exclusion(row.article_id, row.page_id, row.canonical_title),
        "Excluded article in public output",
      );
    const old = prior.get(entry.week_start);
    if (old) {
      assert(entry.revision >= old.revision, "Revision regression");
      if (entry.revision === old.revision) {
        assert.equal(entry.status, old.status, "Coverage changed without revision");
        continue;
      }
    }
    assert.equal(entry.status, "complete", "New or revised week is incomplete");
    if (sourceRun) {
      assert.equal(board.week.run_id, sourceRun, "Week was not published by this run");
      assert.equal(board.week.git_sha, sha, "Unexpected publication SHA");
    }
    if (!old || !isDeepStrictEqual(content(board), content(parseBoard(await remote(old), old))))
      changed = true;
  }
  // A manual code rollout can legitimately use the same data.
  return changed || (!sourceRun && sha !== activeSha);
}

export async function readActive(
  origin: string,
  name: string,
  env: NodeJS.ProcessEnv,
  request = fetch,
) {
  assert(
    /^https:\/\/[a-f0-9]{8}\.wikitrends\.pages\.dev$/.test(origin),
    "Expected immutable Pages deployment",
  );
  const id = env.CF_ACCESS_CLIENT_ID;
  const secret = env.CF_ACCESS_CLIENT_SECRET;
  assert(id && secret, "Missing Cloudflare Access service token in v2-publish");
  const response = await request(origin + "/data/v2/" + name, {
    headers: { "CF-Access-Client-Id": id, "CF-Access-Client-Secret": secret },
    redirect: "manual",
    signal: AbortSignal.timeout(20000),
  });
  assert(
    response.ok,
    `Active deployment HTTP ${response.status}. Check Access token and Service Auth policy.`,
  );
  return response.json();
}

async function main() {
  const env = process.env;
  const origin = env.ACTIVE_URL ?? "";
  const sha = env.GITHUB_SHA;
  assert(sha && env.ACTIVE_SHA);
  const source = env.SOURCE_RUN ?? "";
  if (env.GITHUB_EVENT_NAME === "schedule") assert(source, "Missing source run");
  const local = (name: string) => JSON.parse(readFileSync("dist/data/v2/" + name, "utf8"));
  const live = (name: string) => readActive(origin, name, env);
  const index = "meta/weeks.json";
  const publish = await decide(
    parseWeeklyIndex(local(index)),
    parseWeeklyIndex(await live(index)),
    (e) => local(e.file),
    (e) => live(e.file),
    source,
    sha,
    env.ACTIVE_SHA,
  );
  console.log(publish ? "publish" : "unchanged");
}
if (import.meta.main) await main();
