import type { Entry, HomeData, FreshnessData, IndexData } from "./contracts";
export const entry: Entry = {
  slug: "sample",
  category: "science",
  label: "Sample",
  sparkline: Array(30).fill(null),
  stats: {
    latest_views: null,
    pct_1d: null,
    pct_7d: null,
    pct_30d: null,
    pct_yoy: null,
    delta_7d: null,
    peak_date: null,
    peak_views: null,
    rank_all: null,
    rank_category: null,
    avg_daily: null,
  },
};
const scope = {
  schema_version: 1,
  universe: "tracked_topics",
  size: 1,
  as_of: "2026-12-20",
} as const;
export const index: IndexData = { ...scope, topics: [entry] };
export const home: HomeData = {
  ...scope,
  trending: ["sample"],
  most_viewed: ["sample"],
  gainers: [],
  losers: [],
  categories: { science: ["sample"] },
};
export const fresh: FreshnessData = {
  schema_version: 1,
  topic_count: 1,
  missing_topic_count: 0,
  generated_at: "2026-12-21T00:00:00Z",
  latest_complete_date: scope.as_of,
  run_id: "fixture",
  git_sha: "test",
};

export const topic = {
  ...scope,
  slug: entry.slug,
  label: entry.label,
  category: entry.category,
  stats: entry.stats,
  qid: "Q1",
  title: "Sample",
  former_titles: ["Old_title"],
  wiki_url: "https://en.wikipedia.org/wiki/Sample",
  daily: { start: "2026-12-17", views: [4, null, 8, 8] },
  weekly: [{ start: "2026-12-14", views: 20, complete: false }],
  monthly: [{ start: "2026-12-01", views: 20, complete: false }],
};
