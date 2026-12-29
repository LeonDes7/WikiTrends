// Runs inside the Pages concurrency lock, after the verified V2 build.
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFileSync, writeFileSync } from "node:fs";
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

const root = "dist/data/v2/";
const index = "meta/weeks.json";
const manifest = "meta/publication.json";
const digest = (data: string) => createHash("sha256").update(data).digest("hex");
const local = (name: string) => readFileSync(root + name, "utf8");

function publication() {
  const archive = parseWeeklyIndex(JSON.parse(local(index)));
  const files = [index, ...ordered(archive).map((entry) => entry.file)];
  const hashes = Object.fromEntries(files.map((file) => [file, digest(local(file))]));
  const body = JSON.stringify(hashes);
  writeFileSync(root + manifest, body);
  return "wikitrends-v2-" + digest(body);
}

export async function activeReader(origin: string, message: string, request = fetch) {
  assert(/^https:\/\/[a-f0-9]{8}\.wikitrends\.pages\.dev$/.test(origin), "Invalid deployment");
  const id = new URL(origin).hostname.slice(0, 8);
  async function read(file: string, expected: string) {
    assert(/^[a-f0-9]{64}$/.test(expected), "Missing publication checksum");
    const url = "https://wikitrends.pages.dev/data/v2/" + file + "?deployment=" + id;
    const response = await request(url, {
      redirect: "manual",
      cache: "no-store",
      signal: AbortSignal.timeout(20000),
    });
    assert(response.status === 200, "Production data HTTP " + response.status);
    const body = await response.text();
    assert.equal(digest(body), expected, "Production data does not match active deployment");
    return JSON.parse(body);
  }

  // Only the pre-manifest deployment can bootstrap, and only with its pinned index.
  if (id === "d7a7c901") {
    const checksum = "37b5294fe5adb400e0a3e9a8e5093c9da5d75777522a2fdfbf2404d2d8e9ef27";
    return (file: string) => {
      assert(file === index, "Bootstrap with the unchanged production snapshot first");
      return read(file, checksum);
    };
  }
  const match = /^wikitrends-v2-([a-f0-9]{64})$/.exec(message);
  assert(match, "Missing active publication metadata");
  const hashes: Record<string, string> = await read(manifest, match[1] ?? "");
  return (file: string) => read(file, hashes[file] ?? "");
}

async function main() {
  const env = process.env;
  const live = await activeReader(env.ACTIVE_URL ?? "", env.ACTIVE_MESSAGE ?? "");
  const sha = env.GITHUB_SHA;
  assert(sha && env.ACTIVE_SHA);
  const source = env.SOURCE_RUN ?? "";
  if (env.GITHUB_EVENT_NAME === "schedule") assert(source, "Missing source run");
  const publish = await decide(
    parseWeeklyIndex(JSON.parse(local(index))),
    parseWeeklyIndex(await live(index)),
    (e) => JSON.parse(local(e.file)),
    (e) => live(e.file),
    source,
    sha,
    env.ACTIVE_SHA,
  );
  console.log(publish ? "publish" : "unchanged");
}
if (import.meta.main) {
  if (process.argv[2] === "--publication") console.log(publication());
  else await main();
}
