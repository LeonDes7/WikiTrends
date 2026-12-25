import { expect, it } from "vitest";
import { topic } from "./fixtures.test-data";
import { expandDaily, sliceSeries, seriesSummary, alignComparison } from "./series";
import { parseCompare, serializeCompare, compareHref } from "./compare";
it("steps by UTC days including leap day", () => {
  expect(expandDaily({ start: null, views: [] })).toEqual([]);
  expect(expandDaily({ start: "2024-02-28", views: [1, null, 0] })).toEqual([
    { date: "2024-02-28", views: 1, complete: true },
    { date: "2024-02-29", views: null, complete: false },
    { date: "2024-03-01", views: 0, complete: true },
  ]);
});
it.each([
  ["7d", 7],
  ["30d", 30],
  ["90d", 90],
  ["1y", 365],
  ["3y", 1096],
] as const)("anchors %s to the cutoff", (range, n) => {
  const points = sliceSeries(
    { ...topic, daily: { start: "2023-01-01", views: Array(1500).fill(0) } },
    range,
    "daily",
  );
  expect(points).toHaveLength(n);
  expect(points.at(-1)?.date).toBe(topic.as_of);
});
it("preserves gaps, incomplete periods and earliest tied peak", () => {
  const daily = sliceSeries(topic, "7d", "daily");
  expect(daily[1]?.views).toBeNull();
  expect(seriesSummary(daily.reverse())).toEqual({
    average: 20 / 3,
    peakViews: 8,
    peakDate: "2026-12-19",
  });
  expect(seriesSummary([{ date: "2020-01-01", views: null, complete: false }])).toEqual({
    average: null,
    peakViews: null,
    peakDate: null,
  });
  expect(sliceSeries(topic, "7d", "weekly")[0]?.complete).toBe(false);
  expect(sliceSeries(topic, "7d", "monthly")).toEqual([]);
  expect(sliceSeries(topic, "30d", "monthly")[0]).toEqual({
    date: "2026-12-01",
    views: 20,
    complete: false,
  });
});
it("aligns missing dates and normalizes without losing raw values", () => {
  const other = { ...topic, daily: { start: "2026-12-19", views: [0, 0] } };
  const { dates, series } = alignComparison([other, topic], "30d", "daily", "normalized");
  expect(dates).toEqual(["2026-12-17", "2026-12-18", "2026-12-19", "2026-12-20"]);
  expect(series[0]?.values).toEqual([null, null, null, null]);
  expect(series[1]?.raw).toEqual(topic.daily.views);
  expect(series[1]?.values).toEqual([50, null, 100, 100]);
  expect(alignComparison([other, topic], "30d", "daily", "absolute").series[0]?.values).toEqual([
    null,
    null,
    0,
    0,
  ]);
});
it("round trips comparison settings and limits valid unique slugs", () => {
  const state = parseCompare("?topics=bad!,a,b,b,c,d&range=3y&grain=monthly&mode=normalized");
  expect(state).toEqual({
    topics: ["a", "b", "c"],
    range: "3y",
    grain: "monthly",
    mode: "normalized",
  });
  expect(parseCompare(serializeCompare(state))).toEqual(state);
  expect(parseCompare("?topics=../a,UP&range=12&grain=foo&mode=bad")).toEqual({
    topics: [],
    range: "90d",
    grain: "daily",
    mode: "absolute",
  });
  expect(compareHref(["a", "b", "a"])).toBe("/compare/?topics=a,b");
});
