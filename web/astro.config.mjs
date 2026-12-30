// @ts-check
import { createHash } from "node:crypto";
import { readFileSync, writeFileSync, readdirSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { join } from "node:path";
import react from "@astrojs/react";
import tailwindcss from "@tailwindcss/vite";
import { defineConfig } from "astro/config";

import { weeklyEnabled, weeklyHeaders } from "./src/lib/weeklyFlag.ts";
const weekly = weeklyEnabled(process.env.WIKITRENDS_V2_UI);
// Fully static output: Cloudflare Pages serves files only, no server functions.
const site = process.env.WIKITRENDS_SITE_URL || "http://localhost:4321";
export default defineConfig({
  output: "static",
  site,
  integrations: [
    react(),
    {
      name: "static-headers",
      hooks: {
        "astro:config:setup": ({ injectRoute }) => {
          if (!weekly) return;
          if (
            process.env.WIKITRENDS_V2_SNAPSHOT?.includes("v2lake-20000101T000000Z-000000") &&
            !["localhost", "127.0.0.1"].includes(new URL(site).hostname)
          )
            throw Error("Synthetic fixtures require a local preview");
          for (const [pattern, file] of Object.entries({
            "/article": "article.astro",
            "/weekly/[...slug]": "weekly.astro",
            "/weekly/health": "health.astro",
            "/data/v2/[...file]": "export.ts",
          }))
            injectRoute({ pattern, entrypoint: "./src/v2/" + file, prerender: true });
        },
        "astro:build:done": ({ dir }) => {
          const root = fileURLToPath(dir);
          if (weekly) {
            const retired = ["rankings", "categories", "topics", "compare"];
            const sources = ["/", ...retired.flatMap((path) => ["/" + path, "/" + path + "/*"])];
            writeFileSync(
              join(root, "_redirects"),
              sources.map((path) => path + " /weekly/ 302\n").join(""),
            );
          }
          const hashes = new Set();
          for (const file of readdirSync(root, { recursive: true, encoding: "utf8" })) {
            if (!file.endsWith(".html")) continue;
            const html = readFileSync(join(root, file), "utf8");
            for (const match of html.matchAll(/<script(?:\s[^>]*)?>([\s\S]*?)<\/script>/gi)) {
              if (match[1])
                hashes.add(
                  "'sha256-" + createHash("sha256").update(match[1]).digest("base64") + "'",
                );
            }
          }
          const path = join(root, "_headers");
          const template = weeklyHeaders(readFileSync("public/_headers", "utf8"), weekly);
          const result = template.replace(
            "script-src 'self';",
            "script-src 'self' " + [...hashes].sort().join(" ") + ";",
          );
          if (result.split("\n").some((line) => line.length > 2000))
            throw Error("Static header too long");
          writeFileSync(path, result);
          const robots = readFileSync("public/robots.txt", "utf8");
          writeFileSync(
            join(root, "robots.txt"),
            robots.replace("/sitemap.xml", new URL("/sitemap.xml", site).href),
          );
        },
      },
    },
  ],
  vite: {
    define: { "import.meta.env.PUBLIC_WEEKLY_ENABLED": JSON.stringify(weekly) },
    plugins: [
      // Keep utilities from flagged routes out of the V1 stylesheet and its content hash.
      !weekly && {
        name: "v1-style-sources",
        enforce: "pre",
        transform(code, id) {
          if (!id.endsWith("/styles/global.css")) return;
          return (
            code +
            '\n@source not "../components/{Article*,Weekly*,WeekSelector*,Freshness*}.tsx";\n@source not "../v2";\n@source not "../lib/{weekly*,lookup*,article*}.{ts,tsx}";\n@source not "../../e2e/{fixtures/**,article*,lookup*,weekly*,equivalence*}.{ts,mjs}";'
          );
        },
      },
      tailwindcss(),
    ],
    build: {
      rolldownOptions: {
        output: {
          codeSplitting: {
            groups: [
              // Keep the canvas engine separately cacheable under the lazy chart import.
              { name: "zrender", test: /[\\/]node_modules[\\/]zrender[\\/]/ },
            ],
          },
        },
      },
    },
  },
  build: { format: "directory" },
});
