import { defineConfig, chromium } from "@playwright/test";
import { existsSync } from "node:fs";

const baseURL = "http://127.0.0.1:4391";
export default defineConfig({
  testDir: "./e2e",
  timeout: 90000,
  workers: 1,
  reporter: "list",
  use: {
    baseURL,
    headless: true,
    browserName: "chromium",
    ...(process.env.PLAYWRIGHT_USE_CHROME === "1" ||
    (!existsSync(chromium.executablePath()) && process.platform === "win32")
      ? { channel: "chrome" }
      : {}),
  },
  projects: [
    { name: "desktop", use: { viewport: { width: 1280, height: 800 } } },
    {
      name: "mobile",
      use: { viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true },
    },
  ],
  webServer: {
    command: "corepack pnpm preview --host 127.0.0.1 --port 4391",
    url: baseURL,
    reuseExistingServer: false,
  },
});
