import { renderToStaticMarkup as render } from "react-dom/server";
import { afterEach, expect, it, vi } from "vitest";
import ArticleLookup from "../components/ArticleLookup";
import { articleCache } from "./articleCache";
import { sendPendingSearch, takePendingSearch } from "./pendingSearch";
import type { ArticleSeries } from "./articleSeries";
import { parse } from "./articleCompare";
import { createLookupClient } from "./lookup";
import { maxTitleLength } from "./lookupTransport";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

const series = (title: string): ArticleSeries => ({
  requested: title,
  title,
  pageId: 1,
  redirected: false,
  granularity: "daily",
  start: "2026-12-14",
  end: "2026-12-20",
  points: [],
  fetchedAt: new Date().toISOString(),
  agent: "user",
  access: "all-access",
});

it("rejects over-long article titles before any network request", async () => {
  const request = vi.fn<typeof fetch>();
  vi.stubGlobal("fetch", request);
  const client = createLookupClient();
  await expect(
    client.article("x".repeat(maxTitleLength + 1), "7d", "2026-12-20"),
  ).rejects.toMatchObject({ kind: "not_found" });
  expect(request).not.toHaveBeenCalled();
});

it("truncates long search text before sending it to Wikimedia", async () => {
  const request = vi
    .fn<typeof fetch>()
    .mockResolvedValueOnce(Response.json({ query: { search: [] } }));
  vi.stubGlobal("fetch", request);
  await createLookupClient().search("a".repeat(maxTitleLength + 100));
  const url = new URL(String(request.mock.calls[0]?.[0]));
  expect(url.searchParams.get("srsearch")).toBe("a".repeat(maxTitleLength));
});

it("drops over-long titles from shared comparison URLs", () => {
  const long = "b".repeat(maxTitleLength + 1);
  expect(parse("?titles=" + long + "&titles=Earth").titles).toEqual(["Earth"]);
});

it("purges expired cache entries and clears every entry without IndexedDB", async () => {
  vi.stubGlobal("indexedDB", undefined);
  vi.useFakeTimers();
  vi.setSystemTime(Date.parse("2026-12-20T00:00:00Z"));
  const cache = articleCache();
  await cache.put(series("Earth"), "7d");
  expect(await cache.get("Earth", "7d", "2026-12-20")).toBeDefined();
  vi.setSystemTime(Date.parse("2026-12-21T01:00:00Z"));
  await cache.purge();
  expect(await cache.get("Earth", "7d", "2026-12-20")).toBeUndefined();
  await cache.put(series("Mars"), "7d");
  expect(await cache.clear()).toBe(true);
  expect(await cache.get("Mars", "7d", "2026-12-20")).toBeUndefined();
});

it("reports failure, not success, when the stored copy cannot be cleared", async () => {
  vi.stubGlobal("indexedDB", {
    open: () => {
      throw Error("blocked");
    },
  });
  expect(await articleCache().clear()).toBe(false);
});

it("hands a header search to the article page once", () => {
  const store = new Map<string, string>();
  vi.stubGlobal("sessionStorage", {
    getItem: (key: string) => store.get(key) ?? null,
    setItem: (key: string, value: string) => void store.set(key, value),
    removeItem: (key: string) => void store.delete(key),
  });
  expect(sendPendingSearch("  Earth  ")).toBe(true);
  expect(takePendingSearch()).toBe("Earth");
  expect(takePendingSearch()).toBeUndefined();
});

it("offers a clear control and states what the browser keeps", () => {
  const html = render(<ArticleLookup />);
  expect(html).toContain("WikiTrends does not keep search text in the address bar");
  expect(html).toContain("Clear cached article data");
});
