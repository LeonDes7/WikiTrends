import { exclusion, categoryQuery, normalizeTitle } from "./audience";
import { articleCache } from "./articleCache";
import { buckets, day, grainFor, iso, startFor, type ArticleSeries } from "./articleSeries";
import { channel, invalid, LookupFailure, maxTitleLength, object } from "./lookupTransport";
import type { RangeKey } from "./series";
export { LookupFailure };

const action = "https://en.wikipedia.org/w/api.php";
const metrics =
  "https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/en.wikipedia/all-access/user/";
const compact = (date: string) => date.replaceAll("-", "");
export type SearchPage = { titles: string[]; nextOffset: number | null; totalHits?: number };

function page(value: unknown) {
  const { title, pageid, ns, missing, invalid: bad } = object(value);
  if (missing === true || bad === true) throw new LookupFailure("not_found");
  if (
    typeof title !== "string" ||
    !title.trim() ||
    title.includes("|") ||
    /^\.{1,2}$/.test(title.trim()) ||
    typeof pageid !== "number" ||
    !Number.isSafeInteger(pageid) ||
    pageid <= 0 ||
    ns !== 0
  )
    invalid();
  return { title, pageId: pageid };
}

function daily(items: unknown, start: number, end: number, title: string) {
  if (!Array.isArray(items)) invalid();
  if (!items.length) throw new LookupFailure("no_views");
  const values = new Map<number, number>();
  for (const item of items) {
    const { timestamp, views, article } = object(item);
    if (
      typeof timestamp !== "string" ||
      !/^\d{8}00$/.test(timestamp) ||
      typeof views !== "number" ||
      !Number.isSafeInteger(views) ||
      views < 0 ||
      (article !== undefined && article !== title.replaceAll(" ", "_"))
    )
      invalid();
    const date = timestamp.slice(0, 4) + "-" + timestamp.slice(4, 6) + "-" + timestamp.slice(6, 8);
    const t = Date.parse(date);
    if (!Number.isFinite(t) || iso(t) !== date || t < start || t > end || values.has(t)) invalid();
    values.set(t, views);
  }
  return values;
}

export function createLookupClient() {
  const send = channel();
  const cache = articleCache();
  const classified = new Set<string>();
  function blocked(title: string, id?: number) {
    return exclusion(title, id) || classified.has(normalizeTitle(title));
  }
  const pending = new Map<string, Promise<ArticleSeries>>();
  async function query(params: Record<string, string>) {
    const url =
      action +
      "?" +
      new URLSearchParams({
        action: "query",
        format: "json",
        formatversion: "2",
        origin: "*",
        ...params,
      });
    const data = await send(url, "action");
    if (data.error) invalid();
    return { result: object(data.query), continuation: data.continue };
  }
  async function search(input: string, offset = 0): Promise<SearchPage> {
    const text = input.trim().slice(0, maxTitleLength);
    if (blocked(text)) throw new LookupFailure("excluded");
    if (!text) return { titles: [], nextOffset: null };
    if (!Number.isSafeInteger(offset) || offset < 0) invalid();
    const { result, continuation } = await query({
      list: "search",
      srsearch: text,
      srnamespace: "0",
      srprop: "",
      srinfo: "totalhits",
      srlimit: "10",
      sroffset: String(offset),
    });
    if (!Array.isArray(result.search) || result.search.length > 10) invalid();
    const titles = result.search
      .map(page)
      .filter((p) => !blocked(p.title, p.pageId))
      .map((p) => p.title);
    const next = continuation === undefined ? null : object(continuation).sroffset;
    if (
      next !== null &&
      (typeof next !== "number" || !Number.isSafeInteger(next) || next <= offset)
    )
      invalid();
    const hits = result.searchinfo == null ? undefined : object(result.searchinfo).totalhits;
    return {
      titles: [...new Set(titles)],
      nextOffset: next,
      ...(typeof hits === "number" && Number.isSafeInteger(hits) && hits > 0
        ? { totalHits: hits }
        : {}),
    };
  }
  async function load(requested: string, range: RangeKey, endDate: string): Promise<ArticleSeries> {
    const end = Date.parse(endDate);
    if (!requested || requested.length > maxTitleLength || requested.includes("|"))
      throw new LookupFailure("not_found");
    if (!Number.isFinite(end) || iso(end) !== endDate) invalid();
    if (blocked(requested)) throw new LookupFailure("excluded");
    const hit = await cache.get(requested, range, endDate);
    if (hit && blocked(hit.title, hit.pageId)) throw new LookupFailure("excluded");
    if (hit) return hit;
    const {
      result: { pages, redirects },
    } = await query({
      titles: requested,
      redirects: "1",
      prop: "categories",
      clcategories: categoryQuery,
      cllimit: "max",
    });
    if (
      !Array.isArray(pages) ||
      pages.length !== 1 ||
      (redirects !== undefined && !Array.isArray(redirects))
    )
      invalid();
    const { title, pageId } = page(pages[0]);
    const categories = object(pages[0]).categories;
    const direct = Array.isArray(categories) ? categories.map((c) => String(object(c).title)) : [];
    const chain = Array.isArray(redirects)
      ? redirects
          .flatMap((r) => [object(r).from, object(r).to])
          .filter((s): s is string => typeof s === "string")
      : [];
    if (
      exclusion(requested, pageId, title, direct) ||
      chain.some((name) => blocked(name)) ||
      classified.has(normalizeTitle(title))
    ) {
      for (const name of [requested, title, ...chain]) classified.add(normalizeTitle(name));
      throw new LookupFailure("excluded");
    }
    const redirected = Array.isArray(redirects) && redirects.length > 0;
    const canonical = await cache.get(title, range, endDate, redirected ? requested : undefined);
    if (canonical) return { ...canonical, requested, redirected };
    const start = startFor(end, range);
    const granularity = grainFor(range);
    const path = encodeURIComponent(title.replaceAll(" ", "_"));
    const data = await send(
      metrics + path + "/daily/" + compact(iso(start)) + "/" + compact(endDate),
      "views",
    );
    const values = daily(data.items, start, end, title);
    const series: ArticleSeries = {
      requested,
      title,
      pageId,
      redirected,
      granularity,
      start: iso(start),
      end: endDate,
      points: buckets(start, end, granularity, values),
      fetchedAt: new Date().toISOString(),
      agent: "user",
      access: "all-access",
    };
    await cache.put(series, range);
    return series;
  }
  function article(input: string, range: RangeKey, endDate = iso(Date.now() - day)) {
    const requested = input.trim();
    const key = JSON.stringify([requested, range, endDate]);
    const hit = pending.get(key);
    if (hit) return hit;
    const task = load(requested, range, endDate).finally(() => pending.delete(key));
    pending.set(key, task);
    return task;
  }
  return {
    article,
    search,
    purgeCache: () => cache.purge(),
    clearCache: () => cache.clear(),
  };
}
export const lookup = createLookupClient();
