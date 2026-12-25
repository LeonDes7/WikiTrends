// @ts-check
import react from "@astrojs/react";
import tailwindcss from "@tailwindcss/vite";
import { defineConfig } from "astro/config";

// Fully static output: Cloudflare Pages serves files only, no server functions.
export default defineConfig({
  output: "static",
  site: process.env.WIKITRENDS_SITE_URL ?? "http://localhost:4321",
  integrations: [react()],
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
