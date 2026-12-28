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
      // Let redirects reach the browser unchanged, as they do on the deployed origin.
      const response = await route.fetch({ maxRedirects: 0 });
      if (response.status() >= 300 && response.status() < 400) return route.fulfill({ response });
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
        const full = url.searchParams.get("srsearch") === "wiki";
        const titles = next
          ? ["Alpha", "Beta"]
          : full
            ? ["Alpha", ...Array.from({ length: 9 }, (_, i) => "Example " + i)]
            : ["Alpha"];
        return route.fulfill({
          headers,
          json: {
            query: {
              searchinfo: { totalhits: 12 },
              search: titles.map((title, i) => ({ title, pageid: i + 1, ns: 0 })),
            },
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
  await page
    .getByRole("navigation", { name: "Search results pages" })
    .getByRole("button", { name: "Next page" })
    .click();
  const resultPage = page.getByLabel("Search results page", { exact: true });
  await expect(page.locator("#suggestions button")).toHaveCount(1);
  await expect(resultPage).toHaveValue("2");
  const requests = log.external.length;
  await resultPage.selectOption("1");
  await expect(page.locator("#suggestions button")).toHaveCount(10);
  expect(log.external.length).toBe(requests);
  await expect(page.getByRole("button", { name: "Alpha" })).toHaveCount(1);
  expect(log.chart()).toEqual([]);
  await page.getByRole("button", { name: "Alpha" }).click();
  await expect(page.locator(".trend-chart canvas")).toBeVisible({ timeout: 12000 });
  expect(log.chart().length).toBeGreaterThan(0);
  await expect(page.getByText(/Redirected from Alpha/)).toBeVisible();
  await page.getByText("View pageview counts").click();
  await accessible(page);
  await page.getByRole("button", { name: /＋ Compare/ }).click();
  await expect(page.locator(".metric-card")).toHaveCount(1);
  await expect(page.locator(".pick-card")).toHaveCount(2);
  await search();
  await page
    .getByRole("navigation", { name: "Search results pages" })
    .getByRole("button", { name: "Next page" })
    .click();
  await page.getByRole("button", { name: "Beta" }).click();
  await expect(page.getByRole("heading", { name: "Beta" })).toBeVisible({ timeout: 12000 });
  await page.getByRole("button", { name: "Normalized" }).click();
  expect(new URL(page.url()).searchParams.get("titles")).toBe("Alpha|Beta");
  await page.getByText("View pageview counts").click();
  await expect(page.locator('[aria-label="Article data"] tbody tr')).toHaveCount(10);
  const counts = page.getByLabel("Pageview counts page", { exact: true });
  await counts.selectOption({ index: (await counts.locator("option").count()) - 1 });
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

test("V2 navigation, global search, CSP, legacy redirects and responsive sizing", async ({
  page,
  baseURL,
}) => {
  const problems: string[] = [];
  page.on("pageerror", (error) => problems.push(error.message));
  page.on("console", (message) => {
    if (message.type() === "error") problems.push(message.text());
  });
  page.on("request", (request) => {
    if (request.url().includes("/data/v1/")) problems.push(request.url());
  });
  const iconURL = new URL("/favicon.svg", baseURL).href;
  page.on("requestfailed", (request) => {
    const reason = request.failure()?.errorText;
    // Chromium may cancel the tab icon when this test immediately navigates away.
    // Verify the asset independently below and still report HTTP and transport errors.
    if (request.url() === iconURL && reason === "net::ERR_ABORTED") return;
    problems.push(`${reason ?? "Request failed"} ${request.url()}`);
  });
  page.on("response", (response) => {
    if (response.status() >= 400) problems.push(`${response.status()} ${response.url()}`);
  });
  const log = await mock(page, baseURL);
  const widths = [320, 375, 390, 430, 768, 1024, 1280, 1440, 1920];
  async function resize(width: number) {
    await page.setViewportSize({ width, height: 844 });
    await page.evaluate(
      () =>
        new Promise<void>((done) =>
          requestAnimationFrame(() => requestAnimationFrame(() => done())),
        ),
    );
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
      ),
      String(width),
    ).toBeLessThanOrEqual(1);
  }
  async function menu() {
    // After a navigation, zero hydrating islands can also mean the new document has not parsed the header yet.
    await expect(page.locator("#nav")).toBeAttached();
    await expect(page.locator("astro-island[ssr]")).toHaveCount(0);
    const button = page.getByRole("button", { name: "Toggle navigation" });
    if (await button.isVisible()) await button.click();
  }
  await page.goto("/weekly/");
  await expect(page.locator('link[rel="icon"]')).toHaveAttribute("href", "/favicon.svg");
  const icon = await page.request.get(iconURL, { maxRedirects: 0 });
  expect(icon.status()).toBe(200);
  expect(icon.headers()["content-type"]).toMatch(/^image\/svg\+xml\b/i);
  expect(await icon.text()).toContain("<svg");
  await menu();
  const links = page.locator("#nav a");
  await expect(links).toHaveText(["Rankings", "Compare", "About"]);
  for (const [i, path] of ["/weekly/", "/article/?compare=1", "/about/"].entries()) {
    // Rankings links to the current URL. Wait for the new document before
    // checking hydration or the next click can cancel its module requests.
    await Promise.all([
      page.waitForEvent("framenavigated", (frame) => frame === page.mainFrame()),
      links.nth(i).click(),
    ]);
    await page.waitForLoadState("load");
    await expect(page).toHaveURL(baseURL + path);
    await menu();
    await expect(links.nth(i)).toHaveAttribute("aria-current", "page");
  }
  await page.locator(".brand").click();
  await expect(page).toHaveURL(baseURL + "/weekly/");
  await expect(page.locator(".week-scroll")).toBeVisible();
  await expect(page.locator("astro-island[ssr]")).toHaveCount(0);
  for (const width of widths) {
    await resize(width);
    const scroll = page.locator(".week-scroll");
    const extra = await page
      .locator("footer")
      .evaluate(
        (footer) =>
          document.documentElement.scrollHeight -
          (footer.getBoundingClientRect().bottom + window.scrollY),
      );
    expect(extra).toBeLessThanOrEqual(1);
    expect(await scroll.evaluate((e) => e.getBoundingClientRect().right <= innerWidth)).toBe(true);
    if (width <= 430) {
      expect(await scroll.evaluate((e) => e.scrollWidth === e.clientWidth)).toBe(true);
      await page.getByRole("button", { name: /More columns/ }).click();
      expect(await scroll.evaluate((e) => e.scrollWidth > e.clientWidth)).toBe(true);
      await page.getByRole("button", { name: /Fewer columns/ }).click();
    }
    for (const control of [
      page.getByRole("button", { name: "Next page" }),
      page.getByLabel("Ranking page", { exact: true }),
    ]) {
      await control.scrollIntoViewIfNeeded();
      await expect(control).toBeInViewport({ ratio: 0.99 });
    }
  }
  const redirects = readFileSync("dist/_redirects", "utf8").trim().split("\n");
  for (const path of ["/", "/rankings", "/categories", "/topics", "/compare"]) {
    expect(redirects).toContain(path + " /weekly/ 302");
    if (path !== "/") expect(redirects).toContain(path + "/* /weekly/ 302");
    await page.goto(path === "/" ? path : path + "/");
    await expect(page).toHaveURL(baseURL + "/weekly/");
    // A redirect can commit before the new document has parsed any islands.
    await expect(page.locator(".week-scroll")).toBeVisible();
    await expect(page.locator("astro-island[ssr]")).toHaveCount(0);
  }
  const global = page.getByLabel("Find articles").filter({ visible: true }).first();
  await global.fill("Alpha");
  await global.press("Enter");
  await expect(page.locator("#suggestions button")).toBeVisible();
  expect(new URL(page.url()).searchParams.has("q")).toBe(false);
  const input = page.getByRole("searchbox", { name: /Search English/ });
  await input.press("ArrowDown");
  await expect(page.locator("#suggestions button")).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.locator(".trend-chart canvas")).toBeVisible();
  await expect(page.getByText("Open on Wikipedia ↗")).toHaveAttribute(
    "href",
    /^https:\/\/en.wikipedia.org\/w\/index.php\?title=First/,
  );
  await expect(page.getByRole("button", { name: "Copy link" })).toHaveCount(0);
  expect(new URL(page.url()).searchParams.get("titles")).toBe("Alpha");
  await page.goto("/article/?titles=Alpha%7CBeta&mode=invalid");
  await expect(page.getByText(/settings were invalid/)).toBeVisible();
  await expect(page.getByRole("heading", { name: "Beta" })).toBeVisible({ timeout: 10000 });
  for (const width of widths) {
    await resize(width);
    await expect
      .poll(() =>
        page
          .locator(".trend-chart canvas")
          .first()
          .evaluate((c) => Math.abs(c.clientWidth - (c.closest(".trend-chart")?.clientWidth ?? 0))),
      )
      .toBeLessThanOrEqual(1);
  }
  expect(log.external.length).toBeLessThanOrEqual(5);
  const beta = page.getByRole("heading", { name: "Beta" });
  const color = await beta.evaluate((el) => getComputedStyle(el).color);
  await page.getByRole("button", { name: "Remove First" }).click();
  await expect(beta).toHaveCSS("color", color);
  await page.getByRole("button", { name: "Replace Beta" }).click();
  await expect(input).toBeFocused();
  await input.fill("Alpha");
  await input.press("Enter");
  await page.getByRole("button", { name: "Alpha", exact: true }).click();
  await expect(page.getByRole("heading", { name: "First" })).toBeVisible();
  await expect(beta).toHaveCount(0);
  expect(new URL(page.url()).searchParams.get("titles")).toBe("Alpha");
  expect(log.unexpected).toEqual([]);
  expect(problems).toEqual([]);
});

test("direct excluded URLs show a neutral notice and preserve eligible peers", async ({
  page,
  baseURL,
}) => {
  const log = await mock(page, baseURL);
  await page.goto("/article/?titles=%2EXXX%7CBeta");
  await expect(page.getByRole("alert")).toContainText("unavailable");
  await expect(page.getByRole("heading", { name: "Beta" })).toBeVisible();
  await expect(page.locator("body")).not.toContainText(/\.xxx/i);
  await expect(page.locator("main a[href*=wikipedia]")).toHaveCount(1);
  expect(log.external.every((url) => !url.toLowerCase().includes(".xxx"))).toBe(true);
  await page.getByRole("button", { name: "Remove unavailable article" }).click();
  await expect(page).not.toHaveURL(/xxx/i);
  await page.goto("/weekly/");
  await expect(page.locator("astro-island[ssr]")).toHaveCount(0);
  const finder = page.getByLabel("Find articles").filter({ visible: true }).first();
  await finder.fill("Pornhub");
  await finder.press("Enter");
  await expect(page.getByRole("alert")).toContainText("unavailable");
  await expect(page).not.toHaveURL(/pornhub|[?&]q=/i);
  await expect(page.locator("#article-query")).toHaveValue("");
  await expect(page.locator("main")).not.toContainText(/pornhub/i);
});

test("comparison starters wait for a choice and keep series colors aligned", async ({
  page,
  baseURL,
}) => {
  const log = await mock(page, baseURL);
  await page.goto("/article/?compare=1");
  await expect(page.locator(".pick-card")).toHaveCount(3);
  await expect(page.locator(".examples a")).toHaveCount(9);
  expect(log.external).toEqual([]);
  await page.locator(".pick-card").nth(1).click();
  await expect(page.locator("#article-query")).toBeFocused();
  await page.getByRole("button", { name: "Cancel" }).click();
  await page.getByRole("link", { name: /Minecraft vs Roblox/ }).click();
  await expect(page.locator(".article-stats")).toHaveCount(2, { timeout: 12000 });
  await expect(page.locator(".series-peak")).toHaveCount(2);
  await expect(page.locator(".pixel-versus")).toHaveCount(1);
  await expect(page.locator(".score-track")).toHaveCount(6);
  await expect(page.locator('.score-cup[aria-label="Joint highest"]')).toHaveCount(6);
  await expect(page.locator(".trend-chart canvas")).toBeVisible();
  await expect(page.locator(".metric-card h2").first()).toHaveCSS("color", "rgb(56, 189, 248)");
  expect(new URL(page.url()).searchParams.get("titles")).toBe("Minecraft|Roblox");
});

test("header search keeps the query out of the URL even before scripts load", async ({
  browser,
  baseURL,
}) => {
  const context = await browser.newContext({
    javaScriptEnabled: false,
    ...(baseURL ? { baseURL } : {}),
  });
  const page = await context.newPage();
  await page.goto("/weekly/");
  const finder = page.getByLabel("Find articles").filter({ visible: true }).first();
  await finder.fill("Pornhub");
  await finder.press("Enter");
  await expect(page).toHaveURL(/\/weekly\/$/);
  await context.close();
});

test("header search falls back to the search box when session storage is blocked", async ({
  browser,
  baseURL,
}) => {
  const context = await browser.newContext(baseURL ? { baseURL } : {});
  const page = await context.newPage();
  await page.addInitScript(() => {
    Object.defineProperty(window, "sessionStorage", {
      get() {
        throw new DOMException("blocked", "SecurityError");
      },
    });
  });
  await mock(page, baseURL);
  await page.goto("/weekly/");
  await expect(page.locator("astro-island[ssr]")).toHaveCount(0);
  const finder = page.getByLabel("Find articles").filter({ visible: true }).first();
  await finder.fill("Alpha");
  await finder.press("Enter");
  await expect(page).toHaveURL(baseURL + "/article/#search-again");
  expect(new URL(page.url()).search).toBe("");
  await expect(page.getByRole("searchbox", { name: /Search English/ })).toBeFocused();
  await expect(page.getByText("Your browser blocked session storage")).toBeVisible();
  const input = page.getByRole("searchbox", { name: /Search English/ });
  await input.fill("Alpha");
  await input.press("Enter");
  await expect(page.locator("#suggestions button")).toBeVisible();
  await context.close();
});

async function storedArticleCount(page: Page) {
  return page.evaluate(
    () =>
      new Promise<number>((resolve, reject) => {
        const request = indexedDB.open("wikitrends-articles");
        request.onerror = () => reject(request.error);
        request.onsuccess = () => {
          const db = request.result;
          if (!db.objectStoreNames.contains("series")) {
            db.close();
            resolve(0);
            return;
          }
          const get = db.transaction("series").objectStore("series").get("fifo");
          get.onsuccess = () => {
            db.close();
            resolve(((get.result as unknown[] | undefined) ?? []).length);
          };
        };
      }),
  );
}

test("clear cached article data removes stored entries and reports success", async ({
  page,
  baseURL,
}) => {
  const log = await mock(page, baseURL);
  const pageviewRequests = () => log.external.filter((url) => url.includes("wikimedia.org")).length;
  await page.goto("/article/?titles=Alpha");
  await expect(page.locator(".trend-chart canvas")).toBeVisible();
  expect(await storedArticleCount(page)).toBeGreaterThan(0);
  const before = pageviewRequests();
  await page.goto("/article/");
  await expect(page.locator("astro-island[ssr]")).toHaveCount(0);
  await page.getByRole("button", { name: "Clear cached article data" }).click();
  await expect(page.getByText("Cached article data cleared.", { exact: true })).toBeVisible();
  expect(await storedArticleCount(page)).toBe(0);
  await page.goto("/article/?titles=Alpha");
  await expect(page.locator(".trend-chart canvas")).toBeVisible();
  expect(pageviewRequests()).toBeGreaterThan(before);
});

test("privacy stays below article search and toggles in place", async ({ page }) => {
  await page.goto("/article/");
  await expect(page.locator("astro-island[ssr]")).toHaveCount(0);
  const toggle = page.getByText("Privacy & data usage", { exact: true });
  const position = () =>
    toggle.evaluate((el) => {
      const rect = el.getBoundingClientRect();
      return { left: rect.left, top: rect.top + window.scrollY };
    });
  const before = await position();
  const clear = page.getByRole("button", { name: "Clear cached article data" });
  expect(before.top).toBeGreaterThan(
    await clear.evaluate((el) => el.getBoundingClientRect().bottom + window.scrollY),
  );
  await toggle.click();
  await expect(page.getByText(/Requests go directly from your browser/)).toBeVisible();
  expect(await position()).toEqual(before);
  await toggle.click();
  await expect(page.getByText(/Requests go directly from your browser/)).toBeHidden();
});

test("article loading stays inside the chart and range changes preserve scroll", async ({
  page,
  baseURL,
}) => {
  await mock(page, baseURL);
  await page.setViewportSize({ width: 1100, height: 500 });
  let resume!: () => void;
  const hold = new Promise<void>((resolve) => {
    resume = resolve;
  });
  await page.route("https://wikimedia.org/**", async (route) => {
    await hold;
    await route.fallback();
  });
  await page.goto("/article/?titles=Beta&range=7d");
  await expect(page.locator(".chart-panel .chart-loader")).toBeVisible();
  await expect(page.locator("#article-query")).toHaveCount(0);
  resume();
  const plot = page.locator(".trend-chart canvas");
  await expect(plot).toBeVisible({ timeout: 12000 });
  const before = await page.locator(".chart-panel").evaluate((el) => {
    window.scrollTo({
      top: el.getBoundingClientRect().top + window.scrollY - 120,
      behavior: "instant",
    });
    return window.scrollY;
  });
  expect(before).toBeGreaterThan(0);
  const button = page.getByRole("button", { name: "30d", exact: true });
  await button.click();
  await expect(button).toHaveAttribute("aria-pressed", "true");
  await expect(page.locator(".chart-panel .chart-loader")).toHaveCount(0, { timeout: 12000 });
  await expect(plot).toBeVisible();
  expect(Math.abs((await page.evaluate(() => window.scrollY)) - before)).toBeLessThan(4);
});
