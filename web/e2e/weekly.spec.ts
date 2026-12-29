import { test, expect } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
import { existsSync } from "node:fs";
test.skip(!existsSync("dist/weekly/index.html"), "Requires the flagged synthetic build");
for (const path of [
  "/weekly/",
  "/weekly/2026-12-14/",
  "/weekly/2026-11-30/",
  "/weekly/methodology/",
  "/article/",
  "/about/",
  "/article/?compare=1",
]) {
  test("keyboard and WCAG A/AA " + path, async ({ page, baseURL }) => {
    const external: string[] = [];
    await page.route("**/*", (route) => {
      if (new URL(route.request().url()).origin === baseURL) return route.continue();
      external.push(route.request().url());
      return route.abort();
    });
    expect((await page.goto(path))?.status()).toBe(200);
    if (path.includes("methodology")) await expect(page).toHaveURL(/about\/#methodology$/);
    await expect(page.locator("astro-island[ssr]")).toHaveCount(0);
    const toggle = page.getByRole("button", { name: "Toggle navigation" });
    if (await toggle.isVisible()) {
      await toggle.focus();
      await page.keyboard.press("Enter");
    }
    const current = page.locator("#nav [aria-current=page]");
    if (path === "/article/") await expect(current).toHaveCount(0);
    else
      await expect(current).toHaveText(
        path.includes("about") || path.includes("methodology")
          ? "About"
          : path.includes("compare")
            ? "Compare"
            : "Rankings",
      );
    await expect(page.getByText("Latest publication")).toHaveCount(0);
    await page.locator("#nav a").first().focus();
    for (const i of [1, 2]) {
      await page.keyboard.press("Tab");
      await expect(page.locator("#nav a").nth(i)).toBeFocused();
    }
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBe(0);
    const { violations } = await new AxeBuilder({ page })
      .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"])
      .analyze();
    expect(violations.map((v) => [v.id, v.nodes[0]?.html, v.nodes[0]?.failureSummary])).toEqual([]);
    expect(external).toEqual([]);
  });
}
test("weekly archive, partial coverage and paged results", async ({ page }) => {
  await page.goto("/weekly/");
  await expect(page.locator("tbody tr")).toHaveCount(100);
  await expect(page.locator("tbody tr").nth(1).locator("a")).toHaveAttribute(
    "href",
    "/article/?titles=Synthetic+source+2",
  );
  const notice = page.locator(".missing-week");
  await expect(notice).toContainText("Dec 20, 2026");
  await expect(notice).toContainText("delayed, unavailable");
  const picker = page.getByLabel("Published week");
  await expect(picker.locator('option[value="2026-12-07"]')).toHaveText("Dec 07, 2026 · withheld");
  await expect(picker.locator('option[value="2026-12-14"]')).toHaveText(
    "Dec 14, 2026 · incomplete",
  );
  await expect(picker.locator('option[value="2026-11-30"]')).toHaveText("Nov 30, 2026");
  await expect(page.getByText(/2026-12-07 · Withheld/)).toBeVisible();
  await expect(page.getByRole("link", { name: "Compare top 3" })).toHaveAttribute(
    "href",
    "/article/?titles=Synthetic+1%7CSynthetic+3%7CSynthetic+4&range=30d",
  );
  const next = page.getByRole("button", { name: "Next page" });
  await next.focus();
  await page.keyboard.press("Enter");
  await expect(page.locator("tbody tr")).toHaveCount(5);
  await expect(page.locator("tbody tr").first()).toContainText("101");
  await expect(page.locator("astro-island[ssr]")).toHaveCount(0);
  await picker.selectOption("2026-11-30");
  await expect(page).toHaveURL(/2026-11-30\/$/);
  await expect(page.locator(".missing-week")).toHaveCount(0);
  await expect(page.locator("astro-island[ssr]")).toHaveCount(0);
  await page.getByLabel("Published week").selectOption("2026-12-14");
  await expect(page).toHaveURL(/2026-12-14\/$/);
});

test("full-week metrics and filtering preserve official rank and history", async ({ page }) => {
  await page.route("**/*", (r) =>
    new URL(r.request().url()).hostname === "127.0.0.1" ? r.continue() : r.abort(),
  );
  await page.goto("/weekly/");
  await expect(page.locator("astro-island[ssr]")).toHaveCount(0);
  const highlights = page.locator(".week-metrics strong");
  await expect(highlights).toHaveText(["Synthetic 1", "Unavailable", "Unavailable", "105"]);
  const rank = page.locator("tbody th").first();
  await page.getByLabel("Ranking page", { exact: true }).selectOption("2");
  await expect(rank).toHaveText("101");
  await page.getByRole("button", { name: "Previous page" }).click();
  await expect(rank).toHaveText("1");
  const filter = page.getByLabel("Filter by article title");
  await filter.fill("Synthetic 105");
  await expect(rank).toHaveText("105");
  await expect(highlights.last()).toHaveText("105");
  await filter.fill("absent");
  await expect(page.getByText("No matching articles")).toBeVisible();
  await page.getByRole("button", { name: "Clear", exact: true }).click();
  const views = page.getByRole("button", { name: "Observed views" });
  await views.click();
  await views.click();
  await expect(rank).toHaveText("105");
  const selector = page.getByLabel("Published week");
  await expect(selector.locator('option[value="2026-12-07"]')).toBeDisabled();
  await expect(page.locator("astro-island[ssr]")).toHaveCount(0);
  await selector.selectOption("2026-11-30");
  await expect(highlights.last()).toHaveText("4");
  await page.goBack();
  await expect(highlights.last()).toHaveText("105");
  await page.goForward();
  await expect(highlights.last()).toHaveText("4");
  await expect(page.locator("astro-island[ssr]")).toHaveCount(0);
  await selector.selectOption("2026-12-14");
  await expect(page).toHaveURL(/2026-12-14\/$/);
});

test("movement and page size reset pagination without changing the summary", async ({ page }) => {
  await page.goto("/weekly/");
  await expect(page.locator("astro-island[ssr]")).toHaveCount(0);
  await page.getByLabel("Rows per page").selectOption("25");
  const pager = page.getByRole("navigation", { name: "Ranking pages" });
  await expect(pager).toHaveCSS("background-color", "rgba(0, 0, 0, 0)");
  if (await page.evaluate(() => window.innerWidth >= 960)) {
    const rows = page.getByLabel("Rows per page");
    const edge = await rows.evaluate((el) => el.getBoundingClientRect().right);
    const left = await pager.evaluate((el) => el.getBoundingClientRect().left);
    expect(left - edge).toBeGreaterThanOrEqual(0);
    expect(left - edge).toBeLessThanOrEqual(12);
  }
  const width = await pager.evaluate((el) => el.getBoundingClientRect().width);
  const jump = page.getByLabel("Ranking page", { exact: true });
  await jump.selectOption("5");
  await expect(page.getByRole("button", { name: "Next page" })).toBeDisabled();
  await jump.selectOption("2");
  expect(await pager.evaluate((el) => el.getBoundingClientRect().width)).toBe(width);
  await expect(page.locator("tbody th").first()).toHaveText("26");
  await page.getByRole("button", { name: "Rising", exact: true }).click();
  await expect(page.getByText("No matching articles")).toBeVisible();
  await page.getByRole("button", { name: "All articles" }).click();
  await expect(page.locator("tbody th").first()).toHaveText("1");
  await expect(page.locator("tbody tr")).toHaveCount(25);
  await expect(page.locator(".week-metrics strong").last()).toHaveText("105");
});

test("compact rankings expand on a phone", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/weekly/");
  await expect(page.locator("astro-island[ssr]")).toHaveCount(0);
  const streak = page.getByRole("button", { name: "Streak (weeks)" });
  await expect(streak).toBeHidden();
  await page.getByRole("button", { name: /More columns/ }).click();
  await expect(streak).toBeVisible();
  await page.getByRole("button", { name: /Fewer columns/ }).click();
  await expect(streak).toBeHidden();
  await page.getByRole("button", { name: /Week highlights/ }).click();
  await expect(page.locator(".week-metrics")).toBeVisible();
});

test("data details stay below the rankings and toggle in place", async ({ page }) => {
  await page.goto("/weekly/");
  await expect(page.locator("astro-island[ssr]")).toHaveCount(0);
  const toggle = page.locator(".week-info summary");
  const table = page.locator(".week-scroll").first();
  const position = () =>
    toggle.evaluate((el) => {
      const rect = el.getBoundingClientRect();
      return { left: rect.left, top: rect.top + window.scrollY };
    });
  await expect(toggle).toBeVisible();
  await expect(table).toBeVisible();
  const before = await position();
  expect(before.top).toBeGreaterThan(
    await table.evaluate((el) => el.getBoundingClientRect().bottom + window.scrollY),
  );
  await toggle.click();
  await expect(page.getByText("Publication index")).toBeVisible();
  expect(await position()).toEqual(before);
  await toggle.click();
  await expect(page.getByText("Publication index")).toBeHidden();
});
