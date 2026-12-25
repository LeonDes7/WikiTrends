import { afterEach, expect, it, vi } from "vitest";
import { readFileSync } from "node:fs";
import { createLookupClient, LookupError } from "./lookup";

const request = vi.fn<typeof fetch>();
function setup() {
  vi.stubGlobal("fetch", request);
  return createLookupClient();
}
afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
  request.mockReset();
});
const resolved = () =>
  Response.json({ query: { redirects: [{}], pages: [{ title: "A/B ?", pageid: 42, ns: 0 }] } });
it("limits CSP and anonymous GETs to the audited origins", async () => {
  const headers = readFileSync("public/_headers", "utf8");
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
  expect(request.mock.calls[0]?.[0]).toBe(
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
it("encodes search input and returns titles only", async () => {
  request.mockResolvedValueOnce(Response.json({ query: { search: [{ title: "Example" }] } }));
  expect(await setup().search("a&origin=bad")).toEqual(["Example"]);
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
    await expect(pending).resolves.toEqual([]);
    await vi.advanceTimersByTimeAsync(1000);
  }
});
it("allows a retry after rate limiting and preserves monthly gaps", async () => {
  vi.useFakeTimers();
  const client = setup();
  request
    .mockResolvedValueOnce(new Response(null, { status: 429 }))
    .mockResolvedValueOnce(resolved())
    .mockResolvedValueOnce(Response.json({ items: [] }));
  const get = () => client.article("A", "3y", "2026-12-31");
  await expect(get()).rejects.toBeInstanceOf(LookupError);
  const retry = get();
  await vi.advanceTimersByTimeAsync(59999);
  expect(request).toHaveBeenCalledTimes(1);
  await vi.advanceTimersByTimeAsync(1);
  const series = await retry;
  expect(series.points).toHaveLength(36);
  expect(series.points[0]).toEqual({ date: "2024-01-01", views: null, complete: false });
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
