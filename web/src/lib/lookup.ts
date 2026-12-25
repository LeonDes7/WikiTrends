const action = "https://en.wikipedia.org/w/api.php";
const metrics =
  "https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/en.wikipedia/all-access/user/";
const day = 86400000;
const iso = (ms: number) => new Date(ms).toISOString().slice(0, 10);
const compact = (date: string) => date.replaceAll("-", "");
type Range = "7d" | "30d" | "90d" | "1y" | "3y";
type Point = { date: string; views: number | null; complete: boolean };

function object(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== "object" || Array.isArray(value))
    throw Error("Invalid lookup response");
  return value as Record<string, unknown>;
}

export class LookupError extends Error {
  constructor(public readonly status: number) {
    super("Wikipedia lookup failed (" + status + ")");
  }
}

function channel() {
  let queue = Promise.resolve();
  let next = 0;
  return (url: string) => {
    const result = queue.then(async () => {
      const delay = next - Date.now();
      if (delay > 0) await new Promise((resolve) => setTimeout(resolve, delay));
      next = Date.now() + 1000;
      const response = await fetch(url, {
        method: "GET",
        credentials: "omit",
        redirect: "error",
        signal: AbortSignal.timeout(15000),
      });
      if (response.status === 429 || response.status === 503) {
        const retry = response.headers.get("Retry-After");
        const seconds = Number(retry);
        next =
          Date.now() +
          Math.max(
            response.status === 429 ? 60000 : next - Date.now(),
            (Number.isFinite(seconds) ? seconds * 1000 : Date.parse(retry ?? "") - Date.now()) || 0,
          );
      }
      if (!response.ok) throw new LookupError(response.status);
      return object(await response.json());
    });
    queue = result.then(
      () => {},
      () => {},
    );
    return result;
  };
}

function pointsFor(
  items: unknown,
  start: number,
  end: number,
  granularity: "daily" | "weekly" | "monthly",
) {
  if (!Array.isArray(items)) throw Error("Missing pageview items");
  const values = new Map<string, number>();
  for (const item of items) {
    const { timestamp, views } = object(item);
    if (
      typeof timestamp !== "string" ||
      !/^\d{8}00$/.test(timestamp) ||
      typeof views !== "number" ||
      !Number.isSafeInteger(views) ||
      views < 0 ||
      values.has(timestamp)
    )
      throw Error("Invalid pageview item");
    values.set(timestamp, views);
  }
  const points: Point[] = [];
  for (let t = start; t <= end; t += day) {
    const date = iso(t);
    const key = compact(date) + "00";
    const views = values.get(key) ?? null;
    values.delete(key);
    const last = points.at(-1);
    if (
      !last ||
      granularity === "daily" ||
      (granularity === "weekly" ? new Date(t).getUTCDay() === 1 : date.endsWith("-01"))
    ) {
      points.push({ date, views, complete: views !== null });
    } else if (views === null) {
      last.complete = false;
      last.views = null;
    } else if (last.views !== null) last.views += views;
  }
  if (values.size) throw Error("Unexpected pageview date");
  return points;
}

export function createLookupClient() {
  const wikipedia = channel();
  const wikimedia = channel();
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
    const data = await wikipedia(url);
    if (data.error) throw Error("Wikipedia query failed");
    return object(data.query);
  }
  async function search(text: string) {
    if (!text.trim()) return [];
    const { search } = await query({
      list: "search",
      srsearch: text.trim(),
      srnamespace: "0",
      srprop: "",
      srlimit: "10",
    });
    if (!Array.isArray(search)) throw Error("Invalid search results");
    return search.map((item) => {
      const { title } = object(item);
      if (typeof title !== "string") throw Error("Invalid search title");
      return title;
    });
  }
  async function load(requested: string, range: Range, end: number) {
    const { pages, redirects } = await query({ titles: requested, redirects: "1" });
    if (!Array.isArray(pages) || pages.length !== 1) throw Error("Invalid title response");
    const { title, pageid, ns, missing, invalid } = object(pages[0]);
    if (
      missing ||
      invalid ||
      ns !== 0 ||
      typeof title !== "string" ||
      !title.trim() ||
      /^\.{1,2}$/.test(title.trim())
    )
      throw Error("Article unavailable");
    const after = new Date(end + day);
    if (range === "1y" || range === "3y") {
      const month = after.getUTCMonth();
      after.setUTCFullYear(after.getUTCFullYear() - (range === "1y" ? 1 : 3));
      if (after.getUTCMonth() !== month) after.setUTCDate(0);
    } else after.setUTCDate(after.getUTCDate() - parseInt(range, 10));
    const start = after.getTime();
    const granularity = range === "1y" ? "weekly" : range === "3y" ? "monthly" : "daily";
    const path = encodeURIComponent(title.replaceAll(" ", "_"));
    const data = await wikimedia(
      metrics + path + "/daily/" + compact(iso(start)) + "/" + compact(iso(end)),
    );
    return {
      requested,
      title,
      pageId: typeof pageid === "number" ? pageid : null,
      redirected: Array.isArray(redirects) && redirects.length > 0,
      granularity,
      start: iso(start),
      end: iso(end),
      points: pointsFor(data.items, start, end, granularity),
      fetchedAt: new Date().toISOString(),
      agent: "user",
      access: "all-access",
    } as const;
  }
  const cache = new Map<string, { expires: number; result: ReturnType<typeof load> }>();
  async function article(input: string, range: Range, endDate = iso(Date.now() - day)) {
    const requested = input.trim();
    const end = Date.parse(endDate);
    if (!requested || requested.includes("|") || !Number.isFinite(end) || iso(end) !== endDate)
      throw Error("Invalid article or date");
    const key = JSON.stringify([requested, range, endDate]);
    const hit = cache.get(key);
    if (hit && hit.expires > Date.now()) return hit.result;
    cache.delete(key);
    const oldest = cache.keys().next();
    if (cache.size >= 20 && !oldest.done) cache.delete(oldest.value);
    const result = load(requested, range, end);
    cache.set(key, { result, expires: Date.now() + day });
    try {
      return await result;
    } catch (error) {
      if (cache.get(key)?.result === result) cache.delete(key);
      throw error;
    }
  }
  return { search, article };
}

export const lookup = createLookupClient();
