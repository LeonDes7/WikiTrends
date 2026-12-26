import { readFileSync, realpathSync } from "node:fs";
import { basename, join, resolve } from "node:path";
import { parseBoard, parseWeeklyIndex } from "./weeklyData";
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
  const boards = index.weeks.map((entry) => read(entry.file, (input) => parseBoard(input, entry)));
  const latest = boards.find((b) => b.week.week_start === index.latest_week);
  return { index, boards, latest, files };
}
let cached: ReturnType<typeof readSnapshot> | undefined;
export const snapshot = () => (cached ??= readSnapshot(process.env.WIKITRENDS_V2_SNAPSHOT));
