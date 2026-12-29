import { readFileSync } from "node:fs";
import { test, expect, type Page } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";

const policy = readFileSync("dist/_headers", "utf8")
  .split("Content-Security-Policy: ")[1]
  ?.split("\n")[0]
  ?.trim();
const compare = "/compare/?topics=synthetic-1,synthetic-2";
const errors = new WeakMap<Page, string[]>();
test.beforeEach(async ({ page, baseURL }) => {
  const failures: string[] = [];
  errors.set(page, failures);
  if (!policy || !policy.includes("sha256-")) throw Error("Build the synthetic preview first");
  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    if (url.origin !== baseURL) {
      failures.push("external " + url);
      return route.abort();
    }
    if (route.request().resourceType() !== "document") return route.continue();
    // Astro preview does not interpret Cloudflare's _headers file.
    const response = await route.fetch();
    await route.fulfill({
      response,
      headers: { ...response.headers(), "content-security-policy": policy },
    });
  });
  page.on("pageerror", (e) => failures.push(e.message));
  page.on("console", (m) => {
    if (m.type() === "error" || m.text().includes("Content Security Policy"))
      failures.push(m.text() + " " + m.location().url);
  });
  page.on("response", (r) => {
    if (r.url().includes("/data/v1/") && !r.ok()) failures.push(r.url());
  });
  page.on("requestfailed", (r) => {
    if (r.url().includes("/data/v1/")) failures.push(r.url());
  });
});
async function layout(page: Page) {
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth - innerWidth),
  ).toBeLessThanOrEqual(0);
}
test.afterEach(async ({ page }) => {
  expect.soft(errors.get(page)).toEqual([]);
  await layout(page);
});
async function canvas(page: Page) {
  const chart = page.locator("canvas").first();
  await expect(chart).toBeVisible();
  const rect = await chart.boundingBox();
  expect(rect?.width).toBeGreaterThan(0);
  expect(rect?.height).toBeGreaterThan(0);
  await layout(page);
}
async function open(page: Page, path: string) {
  const response = await page.goto(path);
  expect(response?.status()).toBe(200);
  await expect(page.locator("footer")).toContainText("5 tracked topics");
  await expect(page.locator("astro-island[ssr]")).toHaveCount(0);
  await layout(page);
}
test("dashboard and keyboard search", async ({ page }) => {
  await open(page, "/");
  await expect(page.locator(".board table")).toHaveCount(4);
  await expect(page.locator(".directory h3")).toHaveCount(14);
  await expect(page.locator(".universe")).toContainText("Among 5 tracked topics");
  await expect(page.locator("footer")).toContainText("Data through");
  await page.keyboard.press("/");
  await expect(page.getByRole("combobox")).toBeFocused();
  await page.keyboard.type("Synthetic 1");
  await expect(page.getByRole("option")).toHaveCount(1);
  await page.keyboard.press("ArrowDown");
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/topics\/synthetic-1\/$/);
  await canvas(page);
});
test("sortable rankings and locked category", async ({ page }) => {
  await open(page, "/rankings/");
  await page.getByLabel("Filter topics").fill("Synthetic 2");
  await page.getByLabel("Category", { exact: true }).selectOption("science");
  const button = page.getByRole("button", { name: "Views", exact: true });
  await button.click();
  await button.click();
  expect(Object.fromEntries(new URL(page.url()).searchParams)).toMatchObject({
    q: "Synthetic 2",
    cat: "science",
    sort: "latest_views",
    dir: "asc",
  });
  await expect(page.locator("tbody tr")).toHaveCount(1);
  await open(page, "/categories/science/");
  await expect(page.getByLabel("Category", { exact: true })).toHaveCount(0);
  await expect(page.locator("tbody tr")).toHaveCount(5);
  await expect(page.locator("th[aria-sort=ascending]")).toContainText("Cat. rank");
});
test("topic history and chart controls", async ({ page }) => {
  await open(page, "/topics/synthetic-1/");
  await expect(page.locator(".metrics dt")).toHaveCount(10);
  await canvas(page);
  for (const name of ["7D", "30D", "90D", "1Y", "3Y", "Weekly", "Monthly", "Daily"]) {
    const button = page.getByRole("button", { name, exact: true });
    await button.click();
    await expect(button).toHaveAttribute("aria-pressed", "true");
    await canvas(page);
  }
});
test("compare and restore browser history", async ({ page }) => {
  await open(page, compare);
  await expect(page.locator(".comparison thead th")).toHaveCount(3);
  await canvas(page);
  await page.getByRole("button", { name: /Normalized/ }).click();
  await expect(page).toHaveURL(/mode=normalized/);
  await page.getByLabel("Add topic").fill("Synthetic 3");
  await page.getByRole("button", { name: "+ Synthetic 3" }).click();
  await expect(page.locator(".chip")).toHaveCount(3);
  await expect(page.locator(".comparison thead th")).toHaveCount(4);
  const three = page.url();
  await page.getByRole("button", { name: "Remove synthetic-2" }).click();
  await expect(page.locator(".chip")).toHaveCount(2);
  const two = page.url();
  await page.goBack();
  await expect(page).toHaveURL(three);
  await expect(page.locator(".chip")).toHaveCount(3);
  await page.goForward();
  await expect(page).toHaveURL(two);
  await expect(page.locator(".chip")).toHaveCount(2);
  await canvas(page);
});
test("404 recovery", async ({ page }) => {
  const response = await page.goto("/does-not-exist/");
  expect(response?.status()).toBe(404);
  await expect(page.locator("h1")).toContainText("Page not found");
  await expect(page.locator("main a")).toHaveCount(3);
  await expect(page.locator("footer")).toContainText("5 tracked topics");
  // Chromium reports the deliberately missing document as a network diagnostic.
  // Account for this exact URL and status only. All other errors still fail afterEach.
  const expected =
    "Failed to load resource: the server responded with a status of 404 (Not Found) " +
    response?.url();
  const failures = errors.get(page);
  if (failures?.includes(expected)) failures.splice(failures.indexOf(expected), 1);
});
for (const path of [
  "/",
  "/rankings/",
  "/categories/science/",
  "/topics/synthetic-1/",
  compare,
  "/methodology/",
  "/about/",
]) {
  test("WCAG A and AA " + path, async ({ page }) => {
    await open(page, path);
    if (path === compare || path.startsWith("/topics/")) await canvas(page);
    const { violations } = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa"]).analyze();
    expect(
      violations.map((v) => [v.id, v.nodes.map((n) => [n.target, n.failureSummary]).slice(0, 2)]),
    ).toEqual([]);
  });
}
