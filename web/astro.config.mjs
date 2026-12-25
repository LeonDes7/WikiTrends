// @ts-check
import { createHash } from "node:crypto";
import { readFileSync, writeFileSync, readdirSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { join } from "node:path";
import react from "@astrojs/react";
import tailwindcss from "@tailwindcss/vite";
import { defineConfig } from "astro/config";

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
        "astro:build:done": ({ dir }) => {
          const root = fileURLToPath(dir);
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
          const template = readFileSync("public/_headers", "utf8");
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
    plugins: [tailwindcss()],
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
