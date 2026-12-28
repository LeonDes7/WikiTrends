import { existsSync, readFileSync } from "node:fs";
import { test, expect } from "@playwright/test";

test.skip(!existsSync("dist/article/index.html"), "Requires the flagged build");
test("article lookup recovers from a blocked request under the preview CSP", async ({
  page,
  baseURL,
}) => {
  const policy = readFileSync("dist/_headers", "utf8")
    .split("Content-Security-Policy: ")[1]
    ?.split("\n")[0]
    ?.trim();
  if (!policy) throw Error("Missing build CSP");
  let attempts = 0;
  const unexpected: string[] = [];
  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    if (url.origin === baseURL) {
      if (route.request().resourceType() !== "document") return route.continue();
      // Let redirects reach the browser unchanged, as they do on the deployed origin.
      const response = await route.fetch({ maxRedirects: 0 });
      if (response.status() >= 300 && response.status() < 400) return route.fulfill({ response });
      return route.fulfill({
        response,
        headers: { ...response.headers(), "content-security-policy": policy },
      });
    }
    const headers = { "access-control-allow-origin": "*" };
    if (url.origin === "https://en.wikipedia.org" && url.searchParams.get("origin") === "*") {
      const query = url.searchParams.has("list")
        ? { search: [{ title: "Test & title", ns: 0, pageid: 2 }] }
        : { pages: [{ title: "Resolved", ns: 0, pageid: 1 }], redirects: [{}] };
      return route.fulfill({ headers, json: { query } });
    }
    if (url.origin === "https://wikimedia.org") {
      if (++attempts === 1) return route.abort();
      return route.fulfill({
        headers,
        json: { items: [{ timestamp: url.pathname.split("/").at(-1) + "00", views: 42 }] },
      });
    }
    unexpected.push(url.origin);
    return route.abort();
  });
  await page.goto("/weekly/");
  await expect(page.locator("astro-island[ssr]")).toHaveCount(0);
  const search = page.getByRole("searchbox", { name: "Find articles" });
  await search.fill("Test");
  await search.press("Enter");
  await page.getByRole("button", { name: "Test & title" }).click();
  await expect(page.getByRole("alert")).toContainText("Could not load");
  await expect(page.getByRole("link", { name: /Open on Wikipedia/ })).toHaveAttribute(
    "href",
    "https://en.wikipedia.org/w/index.php?title=Test+%26+title",
  );
  await page.getByRole("button", { name: "Retry" }).click();
  await expect(page.getByRole("heading", { name: "Resolved" })).toBeVisible();
  await page.getByText("View pageview counts").click();
  const counts = page.getByLabel("Pageview counts page", { exact: true });
  if (await counts.isVisible()) {
    await counts.selectOption({ index: (await counts.locator("option").count()) - 1 });
  }
  await expect(page.getByRole("cell", { name: "42", exact: true })).toBeVisible();
  expect(attempts).toBe(2);
  expect(unexpected).toEqual([]);
});
