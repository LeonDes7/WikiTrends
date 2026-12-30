import { it, expect } from "vitest";
import { spawnSync } from "node:child_process";
import { mkdirSync, mkdtempSync, rmSync, truncateSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
it("enforces health, file and header limits offline", () => {
  const root = mkdtempSync(join(tmpdir(), "assets-"));
  const verify = () => spawnSync(process.execPath, ["scripts/check-assets.mjs", root]).status;
  try {
    mkdirSync(join(root, "data/v2/meta"), { recursive: true });
    const health = join(root, "data/v2/meta/health.json");
    const headers = join(root, "_headers");
    const policy = "/*\n  Content-Security-Policy: default-src 'self'\n";
    writeFileSync(headers, policy);
    writeFileSync(health, " ".repeat(65536));
    expect(verify()).toBe(0);
    truncateSync(health, 65537);
    expect(verify()).toBe(1);
    truncateSync(health, 1);
    writeFileSync(headers, policy + " ".repeat(2001));
    expect(verify()).toBe(1);
    writeFileSync(headers, policy.repeat(101));
    expect(verify()).toBe(1);
    writeFileSync(headers, policy);
    const large = join(root, "large");
    writeFileSync(large, "");
    truncateSync(large, 25 * 1024 * 1024);
    expect(verify()).toBe(1);
  } finally {
    rmSync(root, { recursive: true });
  }
});
