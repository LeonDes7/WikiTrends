import { test, expect } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
import { existsSync, readFileSync } from "node:fs";
test.skip(!existsSync("dist/weekly/index.html"), "Requires V2");
test("published history without external resources", async ({ page, baseURL }) => {
  const h = JSON.parse(readFileSync("dist/data/v2/meta/health.json", "utf8"));
  expect(h.source_mode).toBe(process.env.HEALTH_MODE ?? "snapshot_only");
  const csp = readFileSync("dist/_headers", "utf8")
    .split("\n")
    .find((l) => l.includes("Content-Security-Policy:"))
    ?.split("Policy:")[1]
    ?.trim();
  if (!csp) throw Error("Missing CSP");
  const problems: string[] = [];
  page.on("console", (m) => {
    if (m.text().startsWith("blocked:")) problems.push(m.text());
  });
  await page.addInitScript(() =>
    document.addEventListener("securitypolicyviolation", (e) =>
      console.error("blocked:" + e.blockedURI),
    ),
  );
  await page.route("**/*", async (route) => {
    const req = route.request();
    if (
      new URL(req.url()).origin !== baseURL ||
      /echarts|zrender/i.test(req.url()) ||
      ["fetch", "xhr"].includes(req.resourceType())
    ) {
      problems.push(req.url());
      return route.abort();
    }
    if (req.resourceType() !== "document") return route.continue();
    const response = await route.fetch();
    return route.fulfill({
      response,
      headers: { ...response.headers(), "content-security-policy": csp },
    });
  });
  await page.clock.setFixedTime(new Date(Date.parse(h.as_of_published_at) + 9 * 86400000));
  await page.goto("/weekly/health/");
  await expect(page.locator("#age")).toBeVisible();
  await expect(page.getByText(h.telemetry_status)).toBeVisible();
  await expect(page.locator("tbody tr")).toHaveCount(h.telemetry?.history.length ?? 0);
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth - innerWidth),
  ).toBeLessThanOrEqual(0);
  expect(
    (
      await new AxeBuilder({ page })
        .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"])
        .analyze()
    ).violations,
  ).toEqual([]);
  expect(problems).toEqual([]);
});
test("weekly link and static timestamp", async ({ browser, baseURL }) => {
  if (!baseURL) throw Error("Missing preview URL");
  const page = await browser.newPage({ javaScriptEnabled: false, baseURL });
  await page.goto("/weekly/");
  await page.getByRole("link", { name: "Pipeline health" }).click();
  await expect(page).toHaveURL(/\/weekly\/health\//);
  await expect(page.locator("[data-published-at]")).toContainText("Z");
  await page.close();
});
