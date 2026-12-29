import type { DailyData, TopicData } from "./contracts";
export const ranges = ["7d", "30d", "90d", "1y", "3y"] as const;
export const grains = ["daily", "weekly", "monthly"] as const;
export type RangeKey = (typeof ranges)[number];
export type GrainKey = (typeof grains)[number];
export type Mode = "absolute" | "normalized";
export interface Point {
  date: string;
  views: number | null;
  complete: boolean;
}
const days = { "7d": 7, "30d": 30, "90d": 90, "1y": 365, "3y": 1096 };
const iso = (time: number) => new Date(time).toISOString().slice(0, 10);
const DAY = 86400000;
export function expandDaily(daily: DailyData): Point[] {
  if (!daily.start) return [];
  const start = Date.parse(daily.start);
  return daily.views.map((views, i) => ({
    date: iso(start + i * DAY),
    views,
    complete: views !== null,
  }));
}
export function sliceSeries(topic: TopicData, range: RangeKey, grain: GrainKey): Point[] {
  const from = iso(Date.parse(topic.as_of) - (days[range] - 1) * DAY);
  const points =
    grain === "daily"
      ? expandDaily(topic.daily)
      : topic[grain].map(({ start, views, complete }) => ({ date: start, views, complete }));
  return points.filter((p) => p.date >= from && p.date <= topic.as_of);
}
export function seriesSummary(points: Point[]) {
  let sum = 0,
    n = 0,
    peakViews: number | null = null,
    peakDate: string | null = null;
  for (const { date, views } of points) {
    if (views === null) continue;
    sum += views;
    n++;
    if (
      peakViews === null ||
      views > peakViews ||
      (views === peakViews && peakDate && date < peakDate)
    ) {
      peakViews = views;
      peakDate = date;
    }
  }
  return { average: n ? sum / n : null, peakViews, peakDate };
}
export function alignComparison(topics: TopicData[], range: RangeKey, grain: GrainKey, mode: Mode) {
  const slices = topics.map((topic) => sliceSeries(topic, range, grain));
  const dates = [...new Set(slices.flatMap((points) => points.map((p) => p.date)))].sort();
  const series = slices.map((points, i) => {
    const summary = seriesSummary(points);
    const peak = summary.peakViews ?? 0;
    const byDate = new Map(points.map((p) => [p.date, p]));
    const raw = dates.map((d) => byDate.get(d)?.views ?? null);
    const complete = dates.map((d) => byDate.get(d)?.complete ?? null);
    const values =
      mode === "absolute"
        ? raw
        : raw.map((v) => (v === null || peak <= 0 ? null : (v / peak) * 100));
    return { topic: topics[i] as TopicData, summary, raw, complete, values };
  });
  return { dates, series, mode, range, grain };
}
export type ChartData = ReturnType<typeof alignComparison>;
