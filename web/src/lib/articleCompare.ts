import { ranges, type Mode, type RangeKey } from "./series";
import { maxTitleLength } from "./lookupTransport";
import { chartPoints, grainFor, type ArticleSeries } from "./articleSeries";
export type Selection = { titles: string[]; range: RangeKey; mode: Mode };
export function distinct(titles: string[]) {
  return [
    ...new Set(titles.map((t) => t.replaceAll("_", " ").trim().normalize("NFC")).filter(Boolean)),
  ];
}
export function parse(query: string) {
  const params = new URLSearchParams(query);
  const titles = distinct(params.getAll("titles").flatMap((t) => t.split("|")))
    .filter((t) => t.length <= maxTitleLength)
    .slice(0, 3);
  const range = ranges.find((r) => r === params.get("range")) ?? "30d";
  const mode: Mode = params.get("mode") === "normalized" ? "normalized" : "absolute";
  return { titles, range, grain: grainFor(range), mode };
}
export function serialize({ titles, range, mode }: Selection) {
  return new URLSearchParams({
    titles: distinct(titles).slice(0, 3).join("|"),
    range,
    mode,
  }).toString();
}
export function align(articles: ArticleSeries[], mode: Mode, range: RangeKey) {
  const dates = [...new Set(articles.flatMap((s) => s.points.map((p) => p.date)))].sort();
  const series = articles.map((article) => {
    const { points, summary } = chartPoints(article);
    const byDate = new Map(points.map((p) => [p.date, p]));
    const raw = dates.map((d) => byDate.get(d)?.views ?? null);
    const complete = dates.map((d) => byDate.get(d)?.complete ?? null);
    const peak = summary.peakViews ?? 0;
    const values =
      mode === "absolute"
        ? raw
        : raw.map((v) => (v === null || peak <= 0 ? null : (v / peak) * 100));
    return {
      topic: { label: article.title, slug: article.title },
      summary,
      raw,
      complete,
      values,
      byDate,
    };
  });
  return { dates, series, mode, range, grain: grainFor(range) };
}
