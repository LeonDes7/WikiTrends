import type { Board, Leader } from "./weeklyData";
import { exclusion } from "./audience.ts";

type Observation = {
  date: string;
  title_key: string;
  rank_published: number;
  views: number;
  excluded: boolean;
};
type Identity = Pick<Leader, "canonical_title" | "page_id" | "resolution_status">;
type WeekMap = { ids: Map<number, number>; titles: Map<string, Leader> };
function previous(start: string) {
  return new Date(Date.parse(start) - 7 * 86400000).toISOString().slice(0, 10);
}
function recalculate(records: Leader[], history: Map<string, WeekMap>) {
  const ids = new Map<number, number>();
  const titles = new Map<string, Leader>();
  const shared = new Set<number>();
  for (const row of records) {
    titles.set(row.article_id, row);
    if (row.page_id) {
      if (ids.has(row.page_id)) shared.add(row.page_id);
      else ids.set(row.page_id, row.rank);
    }
  }
  for (const row of records) {
    function match(week?: WeekMap) {
      if (!week) return null;
      const rank = row.page_id && week.ids.get(row.page_id);
      if (rank) return rank;
      const same = week.titles.get(row.article_id);
      return same && !(same.page_id && row.page_id) ? same.rank : null;
    }
    let date = previous(row.week_start);
    const prior = history.get(date);
    row.previous_rank = match(prior);
    row.rank_delta = row.previous_rank === null ? null : row.previous_rank - row.rank;
    row.movement = !prior
      ? "unknown"
      : row.rank_delta !== null
        ? row.rank_delta > 0
          ? "rising"
          : row.rank_delta < 0
            ? "falling"
            : "steady"
        : [...history.values()].some((w) => match(w) !== null)
          ? "returning"
          : history.size >= 4
            ? "new"
            : "unknown";
    row.streak_weeks = 1;
    while (match(history.get(date)) !== null) {
      row.streak_weeks++;
      date = previous(date);
    }
    row.streak_censored = !history.has(date);
    row.flags = row.flags.filter((f) => !["previous_week_unavailable", "shared_page"].includes(f));
    if (!prior) row.flags.push("previous_week_unavailable");
    if (row.page_id && shared.has(row.page_id)) row.flags.push("shared_page");
  }
  return { ids, titles };
}

// Mirror weekly/rank.py for candidates below the stored leaderboard cutoff.
// At most seven integer ranks contribute, so no half-cent ties are possible.
function candidates(board: Board, observations: Observation[], known: Map<string, Identity>) {
  const groups = new Map<string, { views: number; ranks: number[]; dates: Set<string> }>();
  for (const o of observations) {
    if (o.excluded) continue;
    const group = groups.get(o.title_key) ?? {
      views: 0,
      ranks: [] as number[],
      dates: new Set<string>(),
    };
    if (
      !board.week.observed_dates.includes(o.date) ||
      group.dates.has(o.date) ||
      !Number.isSafeInteger(o.views) ||
      o.views < 0 ||
      !Number.isSafeInteger(o.rank_published) ||
      o.rank_published < 1 ||
      !o.title_key
    )
      throw Error("Invalid weekly candidate");
    group.dates.add(o.date);
    group.views += o.views;
    group.ranks.push(o.rank_published);
    groups.set(o.title_key, group);
  }
  const rows: Leader[] = [];
  for (const [article_id, g] of groups) {
    const info = known.get(article_id);
    rows.push({
      schema_version: 1,
      week_start: board.week.week_start,
      article_id,
      canonical_title: info?.canonical_title ?? article_id,
      page_id: info?.page_id ?? null,
      resolution_status: info?.resolution_status ?? "unresolved",
      rank: 0,
      observed_views: g.views,
      observed_days: g.ranks.length,
      best_daily_rank: Math.min(...g.ranks),
      avg_daily_rank: Math.round((g.ranks.reduce((a, b) => a + b, 0) * 100) / g.ranks.length) / 100,
      previous_rank: null,
      rank_delta: null,
      movement: "unknown",
      streak_weeks: 1,
      streak_censored: true,
      flags: [...(!info ? ["unresolved"] : []), ...(g.ranks.length === 1 ? ["single_day"] : [])],
    });
  }
  return rows.sort(
    (a, b) =>
      b.observed_views - a.observed_views ||
      b.observed_days - a.observed_days ||
      a.best_daily_rank - b.best_daily_rank ||
      a.avg_daily_rank - b.avg_daily_rank ||
      Buffer.compare(Buffer.from(a.article_id), Buffer.from(b.article_id)),
  );
}

export function publicRankings(
  source: Board[],
  silver: (start: string) => Observation[] = () => [],
) {
  const history = new Map<string, WeekMap>();
  const known = new Map<string, Identity>();
  const audit = source
    .slice()
    .sort((a, b) => a.week.week_start.localeCompare(b.week.week_start))
    .map((board) => {
      const start = board.week.week_start;
      const exclusions: { key: string; title: string; rank: number | null; reason: string }[] = [];
      const original = new Map(board.records.map((r) => [r.article_id, r.rank]));
      for (const row of board.records)
        if (row.resolution_status === "resolved") known.set(row.article_id, row);
      function eligible(row: Leader) {
        const reason = exclusion(row.article_id, row.page_id, row.canonical_title);
        if (!reason) return true;
        exclusions.push({
          key: row.page_id ? "id:" + row.page_id : "title:" + row.article_id,
          title: row.article_id,
          rank: original.get(row.article_id) ?? null,
          reason,
        });
        return false;
      }
      const records = board.records.filter(eligible).map((r) => ({ ...r }));
      if (records.length < 1000 && records.length < board.records.length) {
        for (const candidate of candidates(board, silver(start), known)) {
          if (records.length === 1000) break;
          if (!original.has(candidate.article_id) && eligible(candidate)) records.push(candidate);
        }
      }
      records.forEach((row, i) => {
        row.rank = i + 1;
      });
      history.set(start, recalculate(records, history));
      const changes = records
        .filter((r) => original.get(r.article_id) !== r.rank)
        .map((r) => ({
          title: r.article_id,
          from: original.get(r.article_id) ?? null,
          to: r.rank,
        }));
      return {
        board: {
          ...board,
          week: {
            ...board.week,
            leaderboard_count: records.length,
            left_censored: history.size <= 4,
          },
          records,
        },
        exclusions,
        changes,
      };
    });
  return audit;
}
