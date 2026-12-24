// Interfaces derived from schemas/*.schema.json. Parsers check the wire format before use.
export interface Entry {
  slug: string;
  category: string;
  label: string;
  stats: Stats;
  sparkline: Array<number | null>;
}
export interface Stats {
  latest_views: number | null;
  pct_1d: number | null;
  pct_7d: number | null;
  pct_30d: number | null;
  pct_yoy: number | null;
  delta_7d: number | null;
  peak_views: number | null;
  peak_date: string | null;
  avg_daily: number | null;
  rank_all: number | null;
  rank_category: number | null;
}
export interface FreshnessData {
  schema_version: 1;
  latest_complete_date: string;
  generated_at: string;
  run_id: string;
  git_sha: string;
  topic_count: number;
  missing_topic_count: number;
}
export interface HomeData {
  schema_version: 1;
  universe: "tracked_topics";
  size: number;
  as_of: string;
  most_viewed: Array<string>;
  trending: Array<string>;
  gainers: Array<string>;
  losers: Array<string>;
  categories: Record<string, Array<string>>;
}
export interface IndexData {
  schema_version: 1;
  universe: "tracked_topics";
  size: number;
  as_of: string;
  topics: Array<Entry>;
}

type Check = (value: unknown) => boolean;
function record(v: unknown): v is Record<string, unknown> {
  return typeof v === "object" && v !== null && !Array.isArray(v);
}
function shape<T>(checks: Record<keyof T, Check>) {
  return (v: unknown): v is T =>
    record(v) &&
    Object.keys(v).length === Object.keys(checks).length &&
    (Object.keys(checks) as (keyof T & string)[]).every(
      (k) => Object.hasOwn(v, k) && checks[k](v[k]),
    );
}
const text = (v: unknown): v is string => typeof v === "string";
const day: Check = (v) =>
  text(v) &&
  /^\d{4}-\d\d-\d\d$/.test(v) &&
  Number.isFinite(Date.parse(v)) &&
  new Date(v).toISOString().slice(0, 10) === v;
const count: Check = (v) => typeof v === "number" && Number.isSafeInteger(v) && v >= 0;
const positive: Check = (v) => count(v) && v !== 0;
const optional =
  (check: Check): Check =>
  (v) =>
    v === null || check(v);
const slug: Check = (v) => text(v) && /^[a-z0-9-]+$/.test(v);
const list =
  (limit: number): Check =>
  (v) =>
    Array.isArray(v) && v.length <= limit && v.every(slug);
const version: Check = (v) => v === 1;
const universe = {
  schema_version: version,
  as_of: day,
  size: positive,
  universe: (v: unknown) => v === "tracked_topics",
};
const ratio = optional(Number.isFinite);
const stats = shape<Stats>({
  latest_views: optional(count),
  pct_1d: ratio,
  pct_7d: ratio,
  pct_30d: ratio,
  pct_yoy: ratio,
  delta_7d: optional(Number.isSafeInteger),
  peak_views: optional(count),
  peak_date: optional(day),
  avg_daily: ratio,
  rank_all: optional(positive),
  rank_category: optional(positive),
});
const entry = shape<Entry>({
  slug,
  label: text,
  category: text,
  stats,
  sparkline: (v) => Array.isArray(v) && v.length === 30 && v.every(optional(count)),
});
const freshness = shape<FreshnessData>({
  schema_version: version,
  latest_complete_date: day,
  generated_at: (v) =>
    text(v) &&
    day(v.slice(0, 10)) &&
    /^.{10}T\d\d:\d\d:\d\d(?:\.\d+)?(?:Z|[+-]\d\d:\d\d)$/.test(v) &&
    Number.isFinite(Date.parse(v)),
  topic_count: positive,
  missing_topic_count: count,
  git_sha: text,
  run_id: text,
});
const home = shape<HomeData>({
  ...universe,
  most_viewed: list(20),
  trending: list(20),
  gainers: list(20),
  losers: list(20),
  categories: (v) => record(v) && Object.values(v).every(list(5)),
});
const index = shape<IndexData>({ ...universe, topics: (v) => Array.isArray(v) && v.every(entry) });
export function parseFreshness(v: unknown) {
  if (!freshness(v) || v.missing_topic_count > v.topic_count)
    throw new Error("Invalid freshness data");
  return v;
}
export function parseHome(v: unknown) {
  if (!home(v)) throw new Error("Invalid leaderboard data");
  return v;
}
export function parseIndex(v: unknown) {
  if (
    !index(v) ||
    v.topics.length !== v.size ||
    new Set(v.topics.map((t) => t.slug)).size !== v.size
  )
    throw new Error("Invalid topic index");
  return v;
}
