import { categoryByKey } from "./categories";
import type { Entry } from "./contracts";
export const columns = {
  rank_all: "Rank",
  rank_category: "Cat. rank",
  label: "Topic",
  latest_views: "Views",
  pct_1d: "1d",
  pct_7d: "7d",
  pct_30d: "30d",
  pct_yoy: "YoY",
  delta_7d: "7d gain",
  peak_views: "Peak",
  avg_daily: "Daily avg",
};
export type SortKey = keyof typeof columns;
export type Direction = "asc" | "desc";
export interface Query {
  q: string;
  cat: string;
  sort: SortKey;
  dir: Direction;
  page: number;
}
export function search(entries: Entry[], query: string) {
  const q = query.trim().toLowerCase();
  if (!q) return entries;
  const prefix: Entry[] = [],
    other: Entry[] = [];
  for (const e of entries) {
    const fields = [e.label, e.slug, categoryByKey(e.category)?.displayName ?? e.category].map(
      (s) => s.toLowerCase(),
    );
    if (fields.some((s) => s.startsWith(q))) prefix.push(e);
    else if (fields.some((s) => s.includes(q))) other.push(e);
  }
  return prefix.concat(other);
}
export const filterCategory = (items: Entry[], key: string) =>
  key ? items.filter((e) => e.category === key) : items;
export function sortEntries(items: Entry[], key: SortKey, dir: Direction) {
  const value = (e: Entry) => (key === "label" ? e.label.toLowerCase() : e.stats[key]);
  return [...items].sort((a, b) => {
    const x = value(a),
      y = value(b);
    if (x === y) return a.slug < b.slug ? -1 : a.slug > b.slug ? 1 : 0;
    if (x === null) return 1;
    if (y === null) return -1;
    return (x < y ? -1 : 1) * (dir === "asc" ? 1 : -1);
  });
}
export function paginate<T>(items: T[], page: number, pageSize: number) {
  const size = Math.max(1, Math.floor(pageSize) || 1);
  const pages = Math.max(1, Math.ceil(items.length / size));
  const current = Math.min(pages, Math.max(1, Math.floor(page) || 1));
  return { items: items.slice((current - 1) * size, current * size), page: current, pages };
}
export function parseQuery(query: string, locked = ""): Query {
  const p = new URLSearchParams(query),
    s = p.get("sort") ?? "",
    cat = p.get("cat") ?? "",
    page = Number(p.get("page"));
  return {
    q: p.get("q") ?? "",
    cat: locked || (categoryByKey(cat) ? cat : ""),
    sort: Object.hasOwn(columns, s) ? (s as SortKey) : locked ? "rank_category" : "rank_all",
    dir: p.get("dir") === "desc" ? "desc" : "asc",
    page: Number.isSafeInteger(page) && page > 0 ? page : 1,
  };
}
export const serializeQuery = (q: Query) =>
  "?" + new URLSearchParams({ ...q, page: String(q.page) }).toString();
