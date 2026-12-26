import { test, expect, type Page } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
import { existsSync, readFileSync } from "node:fs";

test.skip(!existsSync("dist/article/index.html"), "Requires the flagged build");
test("a missing comparison member leaves both successful series visible", async ({
  page,
  baseURL,
}) => {
  await mock(page, baseURL);
  await page.goto("/article/?titles=Alpha%7CGone%7CBeta");
  await expect(page.getByRole("alert")).toContainText("Gone");
  for (const title of ["First", "Beta"])
    await expect(page.getByRole("button", { name: "Remove " + title })).toBeVisible({
      timeout: 12000,
    });
  await expect(page.locator("canvas").first()).toBeVisible();
});
test("retry restores one failed series without clearing its peers", async ({ page, baseURL }) => {
  const log = await mock(page, baseURL);
  await page.route("https://en.wikipedia.org/**", (route) =>
    new URL(route.request().url()).searchParams.get("titles") === "Broken"
      ? route.abort()
      : route.fallback(),
  );
  await page.goto("/article/?titles=Alpha%7CBroken%7CBeta");
  await expect(page.getByRole("alert")).toContainText("Broken");
  const peer = page.getByRole("button", { name: "Remove Beta" });
  await expect(peer).toBeVisible({ timeout: 10000 });
  await page.unroute("https://en.wikipedia.org/**");
  const before = log.external.length;
  await page.getByRole("button", { name: "Retry", exact: true }).click();
  await expect(peer).toBeVisible();
  await expect(page.getByRole("button", { name: "Remove Broken" })).toBeVisible();
  await expect(page.getByRole("alert")).toHaveCount(0);
  expect(log.external.slice(before).every((url) => url.includes("Broken"))).toBe(true);
});
async function mock(page: Page, baseURL: string | undefined) {
  const policy = readFileSync("dist/_headers", "utf8")
    .split("Content-Security-Policy: ")[1]
    ?.split("\n")[0]
    ?.trim();
  if (!policy) throw Error("Build the site first");
  const scripts: string[] = [],
    external: string[] = [],
    unexpected: string[] = [];
  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    if (url.origin === baseURL) {
      if (route.request().resourceType() === "script") scripts.push(url.pathname);
      if (route.request().resourceType() !== "document") return route.continue();
      const response = await route.fetch();
      return route.fulfill({
        response,
        headers: { ...response.headers(), "content-security-policy": policy },
      });
    }
    external.push(url.href);
    const headers = { "access-control-allow-origin": "*" };
    if (url.origin === "https://en.wikipedia.org" && url.searchParams.get("origin") === "*") {
      if (url.searchParams.get("list") === "search") {
        const next = url.searchParams.get("sroffset") === "10";
        const titles = next ? ["Alpha", "Beta"] : ["Alpha"];
        return route.fulfill({
          headers,
          json: {
            query: { search: titles.map((title, i) => ({ title, pageid: i + 1, ns: 0 })) },
            ...(next ? {} : { continue: { sroffset: 10 } }),
          },
        });
      }
      const input = url.searchParams.get("titles");
      const title = input === "Alpha" ? "First" : input;
      const info =
        input === "Gone" ? { missing: true } : { title, ns: 0, pageid: title === "Beta" ? 2 : 1 };
      return route.fulfill({
        headers,
        json: {
          query: {
            pages: [info],
            ...(input === "Alpha" ? { redirects: [{ from: "Alpha", to: "First" }] } : {}),
          },
        },
      });
    }
    if (url.origin === "https://wikimedia.org") {
      const stamp = url.pathname.split("/").at(-1) + "00";
      return route.fulfill({
        headers,
        json: { items: [{ timestamp: stamp, views: url.pathname.includes("/Beta/") ? 80 : 42 }] },
      });
    }
    unexpected.push(url.href);
    return route.abort();
  });
  return { external, unexpected, chart: () => scripts.filter((s) => /echarts|zrender/i.test(s)) };
}
async function accessible(page: Page) {
  const { violations } = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa"]).analyze();
  expect(
    violations.map((v) => [v.id, v.nodes.map((n) => [n.target, n.failureSummary]).slice(0, 2)]),
  ).toEqual([]);
}
test("keeps charts lazy, pages search, compares titles and reuses IndexedDB on reload", async ({
  page,
  baseURL,
}) => {
  const log = await mock(page, baseURL);
  for (const route of ["/", "/rankings/", "/article/"]) {
    await page.goto(route, { waitUntil: "networkidle" });
    expect(log.chart()).toEqual([]);
  }
  expect(log.external).toEqual([]);
  const search = async () => {
    await page.getByRole("searchbox", { name: /Search English Wikipedia/ }).fill("wiki");
    await page.getByRole("button", { name: "Search", exact: true }).click();
  };
  await search();
  await page.getByRole("button", { name: "Load more" }).click();
  await expect(page.getByText("All results shown.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Alpha" })).toHaveCount(1);
  expect(log.chart()).toEqual([]);
  await page.getByRole("button", { name: "Alpha" }).click();
  await expect(page.locator(".trend-chart canvas")).toBeVisible({ timeout: 12000 });
  expect(log.chart().length).toBeGreaterThan(0);
  await expect(page.getByText(/Redirected from Alpha/)).toBeVisible();
  await page.getByText("View pageview counts").click();
  await accessible(page);
  await search();
  await page.getByRole("button", { name: "Load more" }).click();
  await page.getByRole("button", { name: "Beta" }).click();
  await expect(page.getByRole("heading", { name: "Beta" })).toBeVisible({ timeout: 12000 });
  await page.getByRole("button", { name: "Normalized" }).click();
  expect(new URL(page.url()).searchParams.get("titles")).toBe("Alpha|Beta");
  await page.getByText("View pageview counts").click();
  await expect(page.getByRole("cell", { name: "100.0", exact: true })).toHaveCount(2);
  await expect(page.locator(".trend-chart canvas")).toBeVisible();
  await accessible(page);
  const before = log.external.length;
  await page.reload();
  await expect(page.getByRole("heading", { name: "Beta" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Normalized" })).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  expect(log.external).toHaveLength(before);
  expect(log.unexpected).toEqual([]);
});
test("keeps a three-way comparison usable with storage blocked", async ({ page, baseURL }) => {
  const log = await mock(page, baseURL);
  await page.addInitScript(() =>
    Object.defineProperty(window, "indexedDB", {
      get() {
        throw new DOMException("blocked", "SecurityError");
      },
    }),
  );
  await page.goto("/article/?titles=Alpha%7CBeta%7CGamma%7CIgnored");
  await expect(page.getByRole("heading", { name: "Gamma" })).toBeVisible({ timeout: 14000 });
  await expect(page.getByRole("heading", { name: "Ignored" })).toHaveCount(0);
  await page.getByRole("button", { name: "Remove Beta" }).click();
  await expect(page.getByRole("heading", { name: "Gamma" })).toBeVisible();
  expect(new URL(page.url()).searchParams.get("titles")).toBe("Alpha|Gamma");
  expect(log.external).toHaveLength(6);
  expect(log.unexpected).toEqual([]);
});

test("a missing title is distinct from transport failure", async ({ page, baseURL }) => {
  const log = await mock(page, baseURL);
  await page.goto("/article/?titles=Gone");
  await expect(page.getByRole("alert")).toContainText("missing or invalid");
  await expect(page.getByRole("button", { name: "Retry" })).toHaveCount(0);
  await expect(page.getByRole("link", { name: /Open on Wikipedia/ })).toBeVisible();
  expect(log.external).toHaveLength(1);
  expect(log.unexpected).toEqual([]);
});
