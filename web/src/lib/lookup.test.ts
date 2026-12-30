import { weeklyHeaders } from "./weeklyFlag";
import { afterEach, expect, it, vi } from "vitest";
import { readFileSync } from "node:fs";
import { createLookupClient, LookupFailure } from "./lookup";
import * as cache from "./articleCache";

const request = vi.fn<typeof fetch>();
function setup() {
  vi.stubGlobal("fetch", request);
  return createLookupClient();
}
afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  vi.useRealTimers();
  request.mockReset();
});
const resolved = () =>
  Response.json({ query: { redirects: [{}], pages: [{ title: "A/B ?", pageid: 42, ns: 0 }] } });
it("limits CSP and anonymous GETs to the audited origins", async () => {
  const headers = weeklyHeaders(readFileSync("public/_headers", "utf8"), true);
  expect(headers.match(/connect-src[^;]+/g)).toEqual([
    "connect-src 'self' https://wikimedia.org https://en.wikipedia.org",
  ]);
  const client = setup();
  expect(request).not.toHaveBeenCalled();
  request.mockResolvedValueOnce(resolved()).mockResolvedValueOnce(
    Response.json({
      items: [
        { timestamp: "2026120100", views: 0 },
        { timestamp: "2026120300", views: 9 },
      ],
    }),
  );
  const get = () => client.article("A & B", "7d", "2026-12-07");
  const series = await get();
  expect(await get()).toEqual(series);
  expect(request).toHaveBeenCalledTimes(2);
  expect(series).toMatchObject({ redirected: true, title: "A/B ?", pageId: 42 });
  expect(series.points.map((p) => p.views)).toEqual([0, null, 9, null, null, null, null]);
  expect(String(request.mock.calls[0]?.[0]).split("&prop=")[0]).toBe(
    "https://en.wikipedia.org/w/api.php?action=query&format=json&formatversion=2&origin=*&titles=A+%26+B&redirects=1",
  );
  expect(request.mock.calls[1]?.[0]).toBe(
    "https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/en.wikipedia/all-access/user/A%2FB_%3F/daily/20261201/20261207",
  );
  for (const [, init] of request.mock.calls)
    expect(init).toEqual({
      method: "GET",
      credentials: "omit",
      redirect: "error",
      signal: expect.any(AbortSignal),
    });
});
it("uses one resolved history across aliases without extending its lifetime", async () => {
  vi.useFakeTimers();
  const client = setup();
  request
    .mockResolvedValueOnce(resolved())
    .mockResolvedValueOnce(
      Response.json({ items: [{ timestamp: "2026120100", article: "A/B_?", views: 9 }] }),
    )
    .mockResolvedValueOnce(resolved());
  const first = client.article("Former", "7d", "2026-12-07");
  await vi.advanceTimersByTimeAsync(1000);
  expect((await first).title).toBe("A/B ?");
  expect((await client.article("A/B ?", "7d", "2026-12-07")).redirected).toBe(false);
  await vi.advanceTimersByTimeAsync(3600000);
  const alias = await client.article("Other", "7d", "2026-12-07");
  expect(alias).toMatchObject({ redirected: true, title: "A/B ?", requested: "Other" });
  expect(await client.article("Other", "7d", "2026-12-07")).toEqual(alias);
  expect(request).toHaveBeenCalledTimes(3);
  await vi.advanceTimersByTimeAsync(23 * 3600000);
  request.mockResolvedValueOnce(Response.json({ query: { pages: [{ missing: true }] } }));
  await expect(client.article("Other", "7d", "2026-12-07")).rejects.toMatchObject({
    kind: "not_found",
  });
  expect(request).toHaveBeenCalledTimes(4);
});

const validDay = { timestamp: "2026120100", views: 3 };
it.each([
  ["missing items", {}],
  ["renamed field", { items: [{ timestamp: validDay.timestamp, count: 3 }] }],
  ["missing timestamp", { items: [{ views: 3 }] }],
  ["numeric string", { items: [{ ...validDay, views: "3" }] }],
  ["boolean", { items: [{ ...validDay, views: true }] }],
  ["negative", { items: [{ ...validDay, views: -3 }] }],
  ["empty", { items: [] }],
  ["non-JSON", "not JSON"],
  ["HTML", "<html>error</html>"],
  ["out of range", { items: [{ ...validDay, timestamp: "2026113000" }] }],
  ["invalid date", { items: [{ ...validDay, timestamp: "2026113100" }] }],
  ["duplicate", { items: [validDay, validDay] }],
  ["project", { items: [{ ...validDay, project: "de.wikipedia" }] }],
  ["identity", { items: [{ ...validDay, article: "Wrong" }] }],
] as const)("rejects %s without caching or retrying", async (name, payload) => {
  vi.useFakeTimers();
  const store = cache.articleCache();
  const put = vi.spyOn(store, "put");
  vi.spyOn(cache, "articleCache").mockReturnValueOnce(store);
  const client = setup();
  request
    .mockResolvedValueOnce(resolved())
    .mockResolvedValueOnce(
      typeof payload === "string" ? new Response(payload) : Response.json(payload),
    );
  const get = () => client.article("Former", "7d", "2026-12-07");
  const first = expect(get()).rejects.toMatchObject({
    kind: name === "empty" ? "no_views" : "invalid",
  });
  await vi.advanceTimersByTimeAsync(3000);
  await first;
  expect(put).not.toHaveBeenCalled();
  expect(request).toHaveBeenCalledTimes(2);
  request
    .mockResolvedValueOnce(resolved())
    .mockResolvedValueOnce(
      Response.json({ items: [{ ...validDay, project: "en.wikipedia", extra: 1 }] }),
    );
  const second = get();
  await vi.advanceTimersByTimeAsync(1000);
  expect((await second).points[0]?.views).toBe(3);
  expect(put).toHaveBeenCalledTimes(1);
  expect(request).toHaveBeenCalledTimes(4);
});

it("encodes search input and returns titles only", async () => {
  request.mockResolvedValueOnce(
    Response.json({ query: { search: [{ title: "Example", pageid: 1, ns: 0 }] } }),
  );
  expect(await setup().search("a&origin=bad")).toEqual({ titles: ["Example"] });
  const url = new URL(String(request.mock.calls[0]?.[0]));
  expect(url.origin + url.pathname).toBe("https://en.wikipedia.org/w/api.php");
  expect(url.searchParams.getAll("origin")).toEqual(["*"]);
  expect(url.searchParams.get("srsearch")).toBe("a&origin=bad");
});
it.each([429, 503])("honors numeric and HTTP-date Retry-After on %i", async (status) => {
  vi.useFakeTimers();
  vi.setSystemTime(new Date("2026-12-20T00:00:00Z"));
  const client = setup();
  for (const retry of ["90", "Sun, 20 Dec 2026 00:03:01 GMT"]) {
    request.mockResolvedValueOnce(
      new Response(null, { status, headers: { "Retry-After": retry } }),
    );
    await expect(client.search("Test")).rejects.toMatchObject({ status });
    request.mockClear();
    request.mockResolvedValueOnce(Response.json({ query: { search: [] } }));
    const pending = client.search("Test");
    await vi.advanceTimersByTimeAsync(89999);
    expect(request).not.toHaveBeenCalled();
    await vi.advanceTimersByTimeAsync(1);
    await expect(pending).resolves.toEqual({ titles: [] });
    await vi.advanceTimersByTimeAsync(1000);
  }
});
it("allows a retry after rate limiting and preserves monthly gaps", async () => {
  vi.useFakeTimers();
  const client = setup();
  request
    .mockResolvedValueOnce(new Response(null, { status: 429 }))
    .mockResolvedValueOnce(resolved())
    .mockResolvedValueOnce(Response.json({ items: [{ timestamp: "2026123100", views: 1 }] }));
  const get = () => client.article("A", "3y", "2026-12-31");
  await expect(get()).rejects.toBeInstanceOf(LookupFailure);
  const retry = get();
  await vi.advanceTimersByTimeAsync(59999);
  expect(request).toHaveBeenCalledTimes(1);
  await vi.advanceTimersByTimeAsync(1);
  await vi.advanceTimersByTimeAsync(1000);
  const series = await retry;
  expect(series.points).toHaveLength(36);
  expect(series.points[0]).toMatchObject({ date: "2024-01-01", views: null, complete: false });
});
it("sums complete Monday weeks and leaves incomplete weeks null", async () => {
  request.mockResolvedValueOnce(resolved()).mockResolvedValueOnce(
    Response.json({
      items: Array.from({ length: 8 }, (_, i) => ({
        timestamp: "202612" + (i + 7).toString().padStart(2, "0") + "00",
        views: 1,
      })),
    }),
  );
  const series = await setup().article("Example", "1y", "2026-12-31");
  expect(series.points.find((p) => p.date === "2026-12-07")?.views).toBe(7);
  expect(series.points.find((p) => p.date === "2026-12-14")?.views).toBeNull();
});

it("reports a retryable timeout separately from connection failures", async () => {
  const client = setup();
  request.mockRejectedValueOnce(new DOMException("timeout", "TimeoutError"));
  await expect(client.search("Timeout")).rejects.toMatchObject({
    kind: "timeout",
    retryable: true,
  });
});

it("blocks known titles before network, filters suggestions and rejects redirected identities", async () => {
  const client = setup();
  await expect(client.article("%2Exxx", "7d")).rejects.toMatchObject({ kind: "excluded" });
  await expect(client.search(".XXX")).rejects.toMatchObject({ kind: "excluded" });
  expect(request).not.toHaveBeenCalled();
  request.mockResolvedValueOnce(
    Response.json({
      query: {
        search: [
          { title: "New name", pageid: 574533, ns: 0 },
          { title: "XVideos", pageid: 29, ns: 0 },
          { title: "XXX (2002 film)", pageid: 415156, ns: 0 },
        ],
      },
    }),
  );
  expect((await client.search("X")).titles).toEqual(["XXX (2002 film)"]);
  request.mockResolvedValueOnce(
    Response.json({
      query: {
        pages: [{ title: ".xxx", pageid: 574533, ns: 0 }],
        redirects: [{ from: "An alias", to: ".xxx" }],
      },
    }),
  );
  await expect(client.article("An alias", "30d")).rejects.toMatchObject({ kind: "excluded" });
  expect(request).toHaveBeenCalledTimes(2);
});
it("uses direct category membership during resolution and caches exclusions", async () => {
  const client = setup();
  request.mockResolvedValueOnce(
    Response.json({
      query: {
        pages: [
          {
            title: "Novel",
            pageid: 893,
            ns: 0,
            categories: [{ title: "Category:Pornographic websites" }],
          },
        ],
      },
    }),
  );
  for (const name of ["Novel", "NOVEL"])
    await expect(client.article(name, "30d")).rejects.toMatchObject({ kind: "excluded" });
  expect(request).toHaveBeenCalledTimes(1);
  expect(new URL(String(request.mock.calls[0]?.[0])).searchParams.get("clcategories")).toContain(
    "Category:Pornographic websites",
  );
});
