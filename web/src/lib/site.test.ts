import { it, expect } from "vitest";
import { readFileSync, existsSync } from "node:fs";
import type { APIContext } from "astro";
import { GET } from "../pages/sitemap.xml";
import { categories } from "./categories";
it("sets security headers and separate immutable and data policies", () => {
  const headers = readFileSync("public/_headers", "utf8");
  for (const rule of [
    "X-Content-Type-Options: nosniff",
    "X-Frame-Options: DENY",
    "Referrer-Policy: strict-origin-when-cross-origin",
    "Permissions-Policy: camera=(), microphone=(), geolocation=()",
    "connect-src 'self'",
    "object-src 'none'",
    "frame-ancestors 'none'",
    "script-src 'self';",
    "max-age=31536000, immutable",
    "max-age=300, stale-while-revalidate=3600",
  ])
    expect(headers).toContain(rule);
  expect(headers).not.toContain("unsafe-eval");
});
it("advertises the canonical sitemap and only published topic pages", async () => {
  expect(readFileSync("public/robots.txt", "utf8").replaceAll("\r", "")).toContain(
    "Allow: /\nSitemap: /sitemap.xml",
  );
  const site = new URL("https://example.org/");
  const response = await GET({ site } as APIContext);
  const xml = await response.text();
  const file = "public/data/v1/index.json";
  const slugs: string[] = existsSync(file)
    ? JSON.parse(readFileSync(file, "utf8")).topics.map((t: { slug: string }) => t.slug)
    : [];
  const paths = [
    "/",
    "/rankings/",
    "/categories/",
    "/compare/",
    "/methodology/",
    "/about/",
    ...categories.map((c) => "/categories/" + c.slug + "/"),
    ...slugs.map((s) => "/topics/" + s + "/"),
  ];
  expect(Array.from(xml.matchAll(/<loc>(.*?)<\/loc>/g), (m) => m[1])).toEqual(
    paths.map((p) => new URL(p, site).href),
  );
});
