import { readFileSync } from "node:fs";
import { parse } from "yaml";
import { it, expect, vi, afterEach } from "vitest";
import { entry, index, home, fresh } from "./fixtures.test-data";
import { parseFreshness, parseIndex, parseHome } from "./contracts";
import { categories, categoryBySlug, categoryByKey, categoryHref, topicHref } from "./categories";
import { describeFreshness } from "./freshness";
import { fetchFreshness, fetchIndex, fetchHome } from "./data";
import { buildSparklineSegments as paths } from "./sparkline";

it("mirrors every category and URL", () => {
  const yaml = readFileSync("../config/categories.yaml", "utf8");
  const config: { categories: Record<string, { display_name: string }> } = parse(yaml);
  const expected = Object.entries(config.categories).map(([key, value]) => [
    key,
    value.display_name,
  ]);
  expect(expected).toHaveLength(14);
  expect(categories.map((c) => [c.key, c.displayName])).toEqual(expected);
  for (const c of categories) {
    expect(categoryByKey(c.key)).toEqual(categoryBySlug(c.slug));
    expect(categoryHref(c.key)).toBe("/categories/" + c.key.replaceAll("_", "-") + "/");
  }
  expect(topicHref("test")).toBe("/topics/test/");
});
it("mirrors required schema fields and rejects extras and omissions", () => {
  for (const [name, data, parse] of [
    ["home", home, parseHome],
    ["index", index, parseIndex],
    ["freshness", fresh, parseFreshness],
  ] as const) {
    const schema = JSON.parse(readFileSync("../schemas/" + name + ".schema.json", "utf8"));
    expect(parse(data)).toEqual(data);
    expect(Object.keys(data).sort()).toEqual(schema.required.sort());
    if (name === "index") {
      expect(Object.keys(entry.stats).sort()).toEqual(schema.$defs.Stats.required.sort());
      expect(Object.keys(entry).sort()).toEqual(schema.$defs.Entry.required.sort());
    }
    for (const key of Object.keys(data))
      expect(() => parse({ ...data, [key]: undefined })).toThrow();
    for (const bad of [null, [], { ...data, schema_version: 2 }, { ...data, extra: 1 }])
      expect(() => parse(bad)).toThrow();
  }
});
it("rejects malformed nested data", () => {
  for (const patch of [
    { slug: "../x" },
    { sparkline: [0] },
    { sparkline: Array(30).fill(-1) },
    { stats: { ...entry.stats, rank_all: 0 } },
    { stats: { ...entry.stats, pct_1d: "0" } },
  ])
    expect(() => parseIndex({ ...index, topics: [{ ...entry, ...patch }] })).toThrow();
  expect(() => parseHome({ ...home, trending: Array(21).fill("x") })).toThrow();
  expect(() => parseHome({ ...home, categories: { science: Array(6).fill("x") } })).toThrow();
  expect(() => parseFreshness({ ...fresh, latest_complete_date: "2026-02-30" })).toThrow();
});
it("uses UTC calendar days for staleness", () => {
  const state = { kind: "published", body: { ...fresh, missing_topic_count: 1 } } as const;
  expect(describeFreshness({ kind: "loading" })).toContain("Checking");
  expect(describeFreshness(state, new Date("2026-12-23T23:59Z"))).toBe(
    "Data through 20 Dec 2026 · 1 tracked topic · 1 missing",
  );
  expect(describeFreshness(state, new Date("2026-12-24"))).toContain("Stale");
});
afterEach(() => {
  vi.unstubAllGlobals();
});
it("shares pending requests and retries failed responses", async () => {
  const mock = vi
    .fn()
    .mockResolvedValueOnce(new Response(null, { status: 503 }))
    .mockResolvedValueOnce(Response.json(index))
    .mockResolvedValueOnce(new Response(null, { status: 404 }))
    .mockResolvedValueOnce(Response.json({}));
  vi.stubGlobal("fetch", mock);
  expect(fetchIndex()).toBe(fetchIndex());
  const result = await fetchIndex();
  if (result.kind !== "error") throw Error("expected error");
  expect(await result.retry()).toEqual({ kind: "ready", data: index });
  expect((await fetchHome()).kind).toBe("unpublished");
  expect((await fetchFreshness()).kind).toBe("error");
  expect(mock.mock.calls.map((c) => c[0])).toEqual([
    "/data/v1/index.json",
    "/data/v1/index.json",
    "/data/v1/home.json",
    "/data/v1/meta/freshness.json",
  ]);
});
it("splits at gaps and handles flat and isolated observations", () => {
  expect(paths(Array(30).fill(null))).toEqual([]);
  expect(paths([1, 2, null, 2, null, 1, 1])).toHaveLength(3);
  expect(paths([1])[0]).toContain("h0.1");
  expect(paths([0, 0]).join()).toBe("M2.0 15.0L98.0 15.0");
  expect(paths([null, 10, null]).join()).not.toMatch(/NaN|Infinity/);
});

import { topic } from "./fixtures.test-data";
import { parseTopic } from "./contracts";
import { fetchTopic } from "./data";
it("matches all topic schema keys and nested definitions", () => {
  const schema = JSON.parse(readFileSync("../schemas/topic.schema.json", "utf8"));
  expect(parseTopic(topic)).toEqual(topic);
  for (const [value, def] of [
    [topic, schema],
    [topic.stats, schema.$defs.Stats],
    [topic.daily, schema.$defs.Daily],
    [topic.weekly[0], schema.$defs.Period],
  ]) {
    expect(Object.keys(value).sort()).toEqual(def.required.sort());
  }
  for (const key of Object.keys(topic))
    expect(() => parseTopic({ ...topic, [key]: undefined })).toThrow();
  for (const patch of [
    { extra: 0 },
    { wiki_url: "javascript:alert(1)" },
    { qid: "123" },
    { daily: { start: null, views: [1] } },
    { daily: { start: "2024-02-30", views: [] } },
    { daily: { ...topic.daily, views: [-1] } },
    { monthly: [{ ...topic.monthly[0], complete: 1 }] },
    { weekly: [{ ...topic.weekly[0], extra: true }] },
    { former_titles: [null] },
    { stats: { ...entry.stats, rank_all: 0 } },
  ])
    expect(() => parseTopic({ ...topic, ...patch })).toThrow();
});
it("rejects unsafe slugs, shares topic requests and retries per slug", async () => {
  const mock = vi
    .fn()
    .mockResolvedValueOnce(new Response(null, { status: 404 }))
    .mockResolvedValueOnce(new Response(null, { status: 503 }))
    .mockResolvedValueOnce(Response.json(topic));
  vi.stubGlobal("fetch", mock);
  expect((await fetchTopic("../bad")).kind).toBe("error");
  expect(mock).not.toHaveBeenCalled();
  expect((await fetchTopic("gone")).kind).toBe("unpublished");
  expect(fetchTopic("sample")).toBe(fetchTopic("sample"));
  const failed = await fetchTopic("sample");
  if (failed.kind !== "error") throw Error("expected error");
  expect(await failed.retry()).toEqual({ kind: "ready", data: topic });
  expect(mock).toHaveBeenLastCalledWith("/data/v1/topics/sample.json");
  expect(mock).toHaveBeenCalledTimes(3);
});
