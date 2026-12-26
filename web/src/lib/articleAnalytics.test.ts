import { afterEach, expect, it, vi } from "vitest";
import { articleCache } from "./articleCache";
import { align, parse, serialize, distinct } from "./articleCompare";
import { buckets, day, iso, type ArticleSeries } from "./articleSeries";
import { compareHref, parseCompare } from "./compare";
import { createLookupClient } from "./lookup";
import { bounded, channel, limits } from "./lookupTransport";

function generator() {
  let seed = 104729;
  return (limit: number) => {
    seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
    return Math.floor((seed / 4294967296) * limit);
  };
}
const base = Date.UTC(2024, 0, 1);
function series(title: string, values: number[]): ArticleSeries {
  const points = buckets(
    base,
    base + (values.length - 1) * day,
    "daily",
    new Map(values.map((v, i) => [base + i * day, v])),
  );
  return {
    requested: title,
    title,
    pageId: 1,
    redirected: false,
    granularity: "daily",
    start: iso(base),
    end: iso(base + (values.length - 1) * day),
    points,
    fetchedAt: iso(base),
    agent: "user",
    access: "all-access",
  };
}
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

it("17: compares calendar boundaries and day counts against UTC spans", () => {
  const rand = generator();
  for (let i = 0; i < 120; i++) {
    const start = base + rand(720) * day,
      end = start + rand(150) * day;
    const grain = i % 2 ? "monthly" : "weekly";
    const values = new Map<number, number>();
    for (let d = start; d <= end; d += day) if (i % 3 === 0 || rand(7)) values.set(d, rand(500));
    let count = 0;
    for (const p of buckets(start, end, grain, values)) {
      const first = Date.parse(p.date),
        date = new Date(first);
      const length =
        grain === "weekly"
          ? 7
          : new Date(Date.UTC(date.getUTCFullYear(), date.getUTCMonth() + 1, 0)).getUTCDate();
      expect(grain === "weekly" ? date.getUTCDay() : date.getUTCDate()).toBe(1);
      const days = Array.from({ length }, (_, n) => first + day * n).filter(
        (d) => d >= start && d <= end,
      );
      const observed = days.filter((d) => values.has(d));
      const complete = observed.length === length;
      expect(p).toMatchObject({
        partial: days.length < length,
        complete,
        observedDays: observed.length,
        expectedDays: days.length,
        views: complete ? observed.reduce((v, d) => v + (values.get(d) ?? 0), 0) : null,
      });
      count += days.length;
    }
    expect(count).toBe((end - start) / day + 1);
  }
});
it("18: classifies HTTP, transport, title and payload errors with retry rules", async () => {
  const rand = generator();
  const cases = [
    ["not_found", () => Response.json({ query: { pages: [{ missing: true }] } })],
    ["not_found", () => Response.json({ query: { pages: [{ invalid: true }] } })],
    ["rate_limited", () => new Response(null, { status: 429 })],
    ["rate_limited", () => new Response(null, { status: 503, headers: { "Retry-After": "15" } })],
    ["unavailable", () => new Response(null, { status: 500 + rand(10) })],
    ["invalid", () => Response.json({ query: { pages: [{ title: "X", pageid: -1, ns: 0 }] } })],
    ["invalid", () => Response.json({ query: { pages: [{ title: "X", pageid: 2, ns: 1 }] } })],
    ["invalid", () => new Response("{")],
    [
      "network",
      () => {
        throw new TypeError("offline");
      },
    ],
    [
      "too_large",
      () => new Response("{}", { headers: { "Content-Length": String(limits.action + 1) } }),
    ],
    ["no_views", () => new Response(null, { status: 404 })],
  ] as const;
  for (let i = 0; i < 110; i++) {
    const [kind, response] = cases[i % cases.length] ?? cases[0];
    const fetch = vi.fn(response);
    vi.stubGlobal("fetch", fetch);
    const call =
      kind === "no_views"
        ? channel()("https://wikimedia.org", "views")
        : createLookupClient().article("X", "7d");
    await expect(call).rejects.toMatchObject({
      kind,
      retryable: ["network", "rate_limited", "unavailable"].includes(kind),
    });
    expect(fetch).toHaveBeenCalledTimes(1);
  }
});
it("19: serializes both hosts under the rolling limit and shares cooldowns", async () => {
  vi.useFakeTimers();
  const rand = generator();
  for (let trial = 0; trial < 100; trial++) {
    const times: number[] = [];
    const waits: number[] = [];
    let active = 0;
    const mock = vi.fn(async () => {
      active++;
      expect(active).toBe(1);
      times.push(Date.now());
      const pause =
        trial === 0 ? 0 : times.length % 17 === 0 ? 60 : times.length % 11 === 0 ? 5 : 0;
      waits.push(pause * 1000);
      await new Promise((resolve) => setTimeout(resolve, rand(1250)));
      active--;
      return pause
        ? new Response(null, {
            status: pause === 60 ? 429 : 503,
            headers: { "Retry-After": pause === 60 ? "2" : "5" },
          })
        : Response.json({});
    });
    vi.stubGlobal("fetch", mock);
    const send = channel();
    const length = 61 + rand(15);
    const work = Promise.allSettled(
      Array.from({ length }, (_, i) =>
        i % 2 ? send("https://wikimedia.org", "views") : send("https://en.wikipedia.org", "action"),
      ),
    );
    await vi.runAllTimersAsync();
    const results = await work;
    expect(results.filter((r) => r.status === "rejected")).toHaveLength(
      waits.filter(Boolean).length,
    );
    expect(times).toHaveLength(length);
    for (const [i, t] of times.entries()) {
      if (i > 0)
        expect(t - (times[i - 1] ?? NaN)).toBeGreaterThanOrEqual(
          Math.max(1000, waits[i - 1] ?? NaN),
        );
      if (i >= 60) expect(t - (times[i - 60] ?? NaN)).toBeGreaterThanOrEqual(60000);
    }
  }
}, 30000);
it("20: rejects advertised, unreported and underreported byte overflows", async () => {
  const rand = generator();
  for (let i = 0; i < 105; i++) {
    const cap = rand(200) + 1;
    const cancel = vi.fn();
    const body = new ReadableStream({
      start(c) {
        c.enqueue(new Uint8Array(cap));
        c.enqueue(new Uint8Array(1));
      },
      cancel,
    });
    const headers = new Headers();
    if (i % 3) headers.set("Content-Length", String(i % 3 === 1 ? cap + 1 : 1));
    const response = new Response(body, { headers });
    const spy = vi.spyOn(body, "getReader");
    await expect(bounded(response, cap)).rejects.toMatchObject({ kind: "too_large" });
    expect(spy).toHaveBeenCalledTimes(i % 3 === 1 ? 0 : 1);
    expect(cancel).toHaveBeenCalled();
  }
  await expect(bounded(new Response("{}"), 2)).resolves.toEqual({});
  expect(limits.views).toBe(1024 * 1024);
  expect(limits.action).toBe(256 * 1024);
});
it("21: preserves union, gaps and per-series peaks in both modes", () => {
  const rand = generator();
  for (let n = 0; n < 120; n++) {
    const articles = Array.from({ length: 1 + rand(3) }, (_, i) => {
      const a = series(
        String(i),
        Array.from({ length: 10 }, () => rand(51)),
      );
      a.points = a.points.filter(() => rand(4) !== 0);
      for (const p of a.points)
        if (!rand(5)) {
          p.complete = false;
          p.partial = true;
        }
      return a;
    });
    const dates = [...new Set(articles.flatMap((a) => a.points.map((p) => p.date)))].sort();
    for (const mode of ["absolute", "normalized"] as const) {
      const data = align(articles, mode, "30d");
      expect(data.dates).toEqual(dates);
      data.series.forEach((s, i) => {
        const expected = dates.map(
          (d) => articles[i]?.points.find((p) => p.date === d && p.complete)?.views ?? null,
        );
        const peak = Math.max(0, ...expected.map((v) => v ?? 0));
        expect(s.raw).toEqual(expected);
        expect(s.values).toEqual(
          mode === "absolute"
            ? expected
            : expected.map((v) => (v === null || !peak ? null : (v / peak) * 100)),
        );
      });
    }
  }
});
it("shares distinct Unicode titles, punctuation and range without changing V1 comparison", () => {
  const titles = ["Tokyo, Japan", "A & B", "東京"];
  expect(
    parse("?" + serialize({ titles: [...titles, "extra"], range: "1y", mode: "normalized" })),
  ).toEqual({ titles, range: "1y", mode: "normalized", grain: "weekly" });
  expect(parse("?titles=A_B%7CA+B%7CC").titles).toEqual(["A B", "C"]);
  expect(compareHref(["alpha", "beta"])).toBe("/compare/?topics=alpha,beta");
  expect(parseCompare("?titles=alpha&topics=beta").topics).toEqual(["beta"]);
});
it("22: checks FIFO and TTL against a generated memory model when IndexedDB fails", async () => {
  vi.useFakeTimers();
  vi.stubGlobal("indexedDB", {
    open() {
      throw Error("blocked");
    },
  });
  const cache = articleCache(),
    rand = generator();
  const model = new Map<string, number>();
  for (let i = 0; i < 140; i++) {
    vi.advanceTimersByTime(rand(3600000));
    const name = "A" + rand(40);
    const item = series(name, [1]);
    await cache.put(item, "7d");
    for (const [title, expiry] of model)
      if (expiry <= Date.now() || name === title) model.delete(title);
    model.set(name, Date.now() + day);
    if (model.size > 20) model.delete([...model.keys()][0] ?? "");
    for (let j = 0; j < 40; j++)
      expect(Boolean(await cache.get("A" + j, "7d", item.end))).toBe(model.has("A" + j));
    expect(await cache.get(name, "30d", item.end)).toBeUndefined();
    expect(await cache.get(name, "7d", "2025-01-01")).toBeUndefined();
  }
  vi.advanceTimersByTime(day);
  for (const name of model.keys()) expect(await cache.get(name, "7d", iso(base))).toBeUndefined();
});
it("uses ten-result pages and a validated continuation, removing overlap", async () => {
  vi.useFakeTimers();
  const fetch = vi.fn(async (url: string) => {
    const params = new URL(url).searchParams;
    expect(params.get("srlimit")).toBe("10");
    const offset = Number(params.get("sroffset"));
    return Response.json({
      query: {
        search: Array.from({ length: 10 }, (_, i) => ({
          title: "T" + (offset + i),
          pageid: offset + i + 1,
          ns: 0,
        })),
      },
      ...(offset ? {} : { continue: { sroffset: 9 } }),
    });
  });
  vi.stubGlobal("fetch", fetch);
  const client = createLookupClient();
  const first = await client.search("test");
  const pending = client.search("test", first.nextOffset ?? 0);
  await vi.advanceTimersByTimeAsync(1000);
  const second = await pending;
  expect(distinct([...first.titles, ...second.titles])).toHaveLength(19);
  expect(second.nextOffset).toBeNull();
});
it.each(
  [
    [],
    [{ timestamp: "2026023000", views: 1 }],
    [{ timestamp: "2026020100", views: -1 }],
    [{ timestamp: "2026020100", views: 0.1 }],
    [{ timestamp: "2026020100", views: 2, article: "Wrong" }],
  ].map((items) => ({ items })),
)("rejects invalid or empty metrics $items", async ({ items }) => {
  vi.useFakeTimers();
  const fetch = vi
    .fn()
    .mockResolvedValueOnce(Response.json({ query: { pages: [{ title: "A", pageid: 1, ns: 0 }] } }))
    .mockResolvedValueOnce(Response.json({ items }));
  vi.stubGlobal("fetch", fetch);
  const pending = expect(
    createLookupClient().article("A", "30d", "2026-02-28"),
  ).rejects.toMatchObject({ kind: items.length ? "invalid" : "no_views" });
  await vi.advanceTimersByTimeAsync(1000);
  await pending;
});
