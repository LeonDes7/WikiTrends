import type { APIRoute } from "astro";
import { existsSync, readFileSync } from "node:fs";
import { categories, categoryHref, topicHref } from "../lib/categories";
import { parseIndex } from "../lib/contracts";
export const GET: APIRoute = async ({ site }) => {
  const path = "public/data/v1/index.json";
  const topics =
    !import.meta.env.PUBLIC_WEEKLY_ENABLED && existsSync(path)
      ? parseIndex(JSON.parse(readFileSync(path, "utf8"))).topics
      : [];
  const routes = import.meta.env.PUBLIC_WEEKLY_ENABLED
    ? [
        "/about/",
        "/article/",
        "/weekly/",
        "/weekly/methodology/",
        ...(await import("../lib/weeklySnapshot"))
          .snapshot()
          .index.weeks.map((e) => "/weekly/" + e.week_start + "/"),
      ]
    : [
        "/",
        "/rankings/",
        "/categories/",
        "/compare/",
        "/methodology/",
        "/about/",
        ...categories.map((c) => categoryHref(c.key)),
        ...topics.map((t) => topicHref(t.slug)),
      ];
  return new Response(
    '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' +
      routes.map((p) => "<url><loc>" + new URL(p, site).href + "</loc></url>").join("\n") +
      "</urlset>",
    { headers: { "Content-Type": "application/xml" } },
  );
};
