type Parser<T> = (input: unknown) => T;
function requireValue(condition: unknown, field: string): asserts condition {
  if (!condition) throw Error("Invalid weekly export: " + field);
}
function object<S extends Record<string, Parser<unknown>>>(shape: S) {
  return (input: unknown) => {
    requireValue(input && typeof input === "object" && !Array.isArray(input), "object");
    const value = input as Record<string, unknown>;
    for (const key of Object.keys(value))
      requireValue(Object.hasOwn(shape, key), "unexpected " + key);
    const pairs = Object.entries(shape).map(([key, parse]) => {
      try {
        return [key, parse(value[key])];
      } catch (e) {
        throw Error(key + ": " + String(e), { cause: e });
      }
    });
    return Object.fromEntries(pairs) as { [K in keyof S]: ReturnType<S[K]> };
  };
}
function list<T>(parse: Parser<T>, max = Infinity) {
  return (value: unknown) => {
    requireValue(Array.isArray(value) && value.length <= max, "list");
    return value.map(parse);
  };
}
const nullable =
  <T>(parse: Parser<T>) =>
  (v: unknown) =>
    v === null ? null : parse(v);
function choice<const T extends readonly (number | string)[]>(...allowed: T) {
  return (v: unknown) => {
    requireValue(
      allowed.some((a) => a === v),
      allowed.join("/"),
    );
    return v as T[number];
  };
}
function integer(min = -Infinity, max = Infinity) {
  return (v: unknown) => {
    requireValue(
      typeof v === "number" && Number.isSafeInteger(v) && v >= min && v <= max,
      "integer",
    );
    return v;
  };
}
function bool(v: unknown) {
  requireValue(typeof v === "boolean", "boolean");
  return v;
}
function str(v: unknown) {
  requireValue(typeof v === "string", "string");
  return v;
}
function text(v: unknown) {
  const s = str(v);
  requireValue(s.trim(), "empty string");
  return s;
}
function date(v: unknown) {
  const s = str(v);
  requireValue(/^\d{4}-\d\d-\d\d$/.test(s) && new Date(s).toISOString().slice(0, 10) === s, "date");
  return s;
}
function monday(v: unknown) {
  const s = date(v);
  requireValue(new Date(s).getUTCDay() === 1, "Monday");
  return s;
}
const version = choice(1);
const publication = {
  schema_version: version,
  week_start: monday,
  status: choice("incomplete", "complete"),
  revision: integer(1),
};
const entry = object({ ...publication, file: text });
export type Entry = ReturnType<typeof entry>;
const index = object({
  schema_version: version,
  window_start: nullable(date),
  window_end: nullable(date),
  latest_week: nullable(monday),
  withheld_weeks: list(monday),
  weeks: list(entry, 54),
});
export function parseWeeklyIndex(input: unknown) {
  const data = index(input);
  const starts = data.weeks.map((e) => e.week_start);
  const all = [...starts, ...data.withheld_weeks];
  requireValue(new Set(all).size === all.length, "duplicate week");
  requireValue(data.latest_week === (starts.sort().at(-1) ?? null), "latest week");
  for (const e of data.weeks)
    requireValue(e.file === "weeks/" + e.week_start + "-r" + e.revision + ".json", "file");
  return data;
}
const week = object({
  ...publication,
  week_end: date,
  observed_dates: list(date, 7),
  missing_dates: list(date, 2),
  delayed_dates: list(date, 7),
  published_at: text,
  leaderboard_count: integer(0, 1000),
  run_id: text,
  git_sha: text,
  left_censored: bool,
  source: choice("top_api"),
});
export function parseWeek(input: unknown) {
  const w = week(input);
  const days = Array.from({ length: 7 }, (_, i) =>
    new Date(Date.parse(w.week_start) + i * 86400000).toISOString().slice(0, 10),
  );
  requireValue(
    w.week_end === days[6] &&
      [...w.observed_dates, ...w.missing_dates].sort().join() === days.join() &&
      w.delayed_dates.every((d) => w.observed_dates.includes(d)),
    "week coverage",
  );
  requireValue((w.status === "complete") === (w.observed_dates.length === 7), "status");
  date(w.published_at.slice(0, 10));
  requireValue(
    /^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d/.test(w.published_at) &&
      Number.isFinite(Date.parse(w.published_at)),
    "published_at",
  );
  return w;
}
export type Week = ReturnType<typeof parseWeek>;
const leader = object({
  schema_version: version,
  article_id: text,
  page_id: nullable(integer()),
  canonical_title: str,
  resolution_status: choice("resolved", "unresolved"),
  week_start: monday,
  rank: integer(1, 1000),
  observed_views: integer(0),
  observed_days: integer(1, 7),
  best_daily_rank: integer(1),
  avg_daily_rank: (v: unknown) => {
    requireValue(typeof v === "number" && Number.isFinite(v) && v >= 1, "average");
    return v;
  },
  previous_rank: nullable(integer()),
  rank_delta: nullable(integer()),
  movement: choice("new", "returning", "rising", "falling", "steady", "unknown"),
  streak_weeks: integer(1),
  streak_censored: bool,
  flags: list(str),
});
export function parseLeader(input: unknown) {
  const row = leader(input);
  if (row.resolution_status === "resolved")
    requireValue(
      row.canonical_title.trim() && !row.canonical_title.includes("|"),
      "canonical title",
    );
  return row;
}
export type Leader = ReturnType<typeof parseLeader>;
const board = object({
  schema_version: version,
  week: parseWeek,
  records: list(parseLeader, 1000),
});
export function parseBoard(input: unknown, expected?: Entry) {
  const data = board(input);
  const w = data.week;
  if (expected)
    requireValue(
      expected.week_start === w.week_start &&
        expected.status === w.status &&
        expected.revision === w.revision,
      "index mismatch",
    );
  requireValue(
    new Set(data.records.map((r) => r.article_id)).size === data.records.length &&
      w.leaderboard_count === data.records.length &&
      data.records.every(
        (r, i) =>
          r.rank === i + 1 &&
          r.week_start === w.week_start &&
          r.observed_days <= w.observed_dates.length,
      ),
    "leaderboard",
  );
  return data;
}
export type Board = ReturnType<typeof parseBoard>;
