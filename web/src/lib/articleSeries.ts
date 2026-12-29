import { seriesSummary, type GrainKey, type RangeKey } from "./series";
export const day = 86400000;
export const iso = (time: number) => new Date(time).toISOString().slice(0, 10);
export const grainFor = (range: RangeKey): GrainKey =>
  range === "3y" ? "monthly" : range === "1y" ? "weekly" : "daily";
export type Point = {
  date: string;
  views: number | null;
  complete: boolean;
  partial: boolean;
  observedDays: number;
  expectedDays: number;
};
export type ArticleSeries = {
  requested: string;
  title: string;
  pageId: number;
  redirected: boolean;
  granularity: GrainKey;
  start: string;
  end: string;
  points: Point[];
  fetchedAt: string;
  agent: "user";
  access: "all-access";
};

export function startFor(end: number, range: RangeKey) {
  const after = new Date(end + day);
  if (range === "1y" || range === "3y") {
    const month = after.getUTCMonth();
    after.setUTCFullYear(after.getUTCFullYear() - (range === "1y" ? 1 : 3));
    if (after.getUTCMonth() !== month) after.setUTCDate(0);
  } else after.setUTCDate(after.getUTCDate() - parseInt(range, 10));
  return after.getTime();
}

export function buckets(
  start: number,
  end: number,
  grain: GrainKey,
  values: ReadonlyMap<number, number>,
): Point[] {
  const result: Point[] = [];
  const first = new Date(start);
  if (grain === "weekly") first.setUTCDate(first.getUTCDate() - ((first.getUTCDay() + 6) % 7));
  if (grain === "monthly") first.setUTCDate(1);
  for (let t = first.getTime(); t <= end;) {
    const next = new Date(t);
    if (grain === "monthly") next.setUTCMonth(next.getUTCMonth() + 1);
    else next.setUTCDate(next.getUTCDate() + (grain === "weekly" ? 7 : 1));
    const from = Math.max(start, t),
      until = Math.min(end + day, next.getTime());
    const partial = from !== t || until !== next.getTime();
    const expectedDays = (until - from) / day;
    let sum = 0,
      observedDays = 0;
    for (let d = from; d < until; d += day) {
      const views = values.get(d);
      if (views !== undefined) {
        observedDays++;
        sum += views;
      }
    }
    const complete = !partial && observedDays === expectedDays;
    result.push({
      date: iso(t),
      views: complete ? sum : null,
      partial,
      complete,
      observedDays,
      expectedDays,
    });
    t = next.getTime();
  }
  return result;
}

export function chartPoints(series: ArticleSeries) {
  const points = series.points.map((p) => ({
    ...p,
    views: p.complete && !p.partial ? p.views : null,
  }));
  return { points, summary: seriesSummary(points) };
}
