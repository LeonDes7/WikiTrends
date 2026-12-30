import { gunzipSync } from "node:zlib";
import { publicRankings } from "./publicRankings.ts";
import { existsSync, readFileSync, realpathSync } from "node:fs";
import { basename, join, resolve } from "node:path";
import { parseBoard, parseWeeklyIndex } from "./weeklyData.ts";
import { buildHealth } from "./weeklyHealth.ts";
export function readSnapshot(path: string | undefined) {
  if (!path || !/^v2lake-\d{8}T\d{6}Z-[a-f0-9]{6}$/.test(basename(resolve(path))))
    throw Error("Set WIKITRENDS_V2_SNAPSHOT to a restored v2lake- snapshot directory");
  const root = realpathSync(path);
  const files = new Map<string, string>();
  function read<T>(file: string, parse: (value: unknown) => T) {
    const target = join(root, "export", file);
    try {
      if (realpathSync(target) !== target) throw Error("Unexpected symlink");
      const raw = readFileSync(target, "utf8");
      const data = parse(JSON.parse(raw));
      files.set(file, raw);
      return data;
    } catch (e) {
      throw Error(file + ": " + String(e), { cause: e });
    }
  }
  const index = read("meta/weeks.json", parseWeeklyIndex);
  const rawBoards = index.weeks.map((entry) =>
    read(entry.file, (input) => parseBoard(input, entry)),
  );
  const audit = publicRankings(rawBoards, (start) => {
    const file = join(root, "silver", "v2_observations", start + ".json.gz");
    if (!existsSync(file)) return [];
    if (realpathSync(file) !== file) throw Error("Unsafe observation path");
    return JSON.parse(
      gunzipSync(readFileSync(file), { maxOutputLength: 32 * 1024 * 1024 }).toString("utf8"),
    );
  });
  const boards = audit.map(({ board }) => {
    const entry = index.weeks.find((e) => e.week_start === board.week.week_start);
    if (!entry) throw Error("Missing publication");
    const checked = parseBoard(board, entry);
    files.set(entry.file, JSON.stringify(checked));
    return checked;
  });
  const latest = boards.find((b) => b.week.week_start === index.latest_week);
  const health = buildHealth(root, boards, index.withheld_weeks.length, latest);
  files.set("meta/health.json", JSON.stringify(health));
  return { index, boards, latest, files, audit, health };
}
let cached: ReturnType<typeof readSnapshot> | undefined;
export const snapshot = () => (cached ??= readSnapshot(process.env.WIKITRENDS_V2_SNAPSHOT));
