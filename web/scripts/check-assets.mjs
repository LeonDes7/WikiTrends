import { readdirSync, statSync, readFileSync } from "node:fs";
import { join } from "node:path";
import assert from "node:assert/strict";

export function check(root) {
  const files = readdirSync(root, { recursive: true })
    .map((f) => f.replaceAll("\\", "/"))
    .map((path) => ({ path, size: statSync(join(root, path)).size }))
    .filter((f) => statSync(join(root, f.path)).isFile());
  const data = files.filter((f) => f.path.startsWith("data/v2/"));
  const bytes = (list) => list.reduce((s, f) => s + f.size, 0);
  const health = data.find((f) => f.path === "data/v2/meta/health.json")?.size;
  const lines = readFileSync(join(root, "_headers"), "utf8").split(/\r?\n/);
  const rules = lines.filter((l) => /^[^#\s]/.test(l)).length;
  const longest = Math.max(...lines.map((l) => l.length));
  const csp = lines.find((l) => l.trimStart().startsWith("Content-Security-Policy:"))?.length;
  console.log({
    files: files.length,
    bytes: bytes(files),
    dataFiles: data.length,
    dataBytes: bytes(data),
    health,
    longest,
    csp,
    rules,
  });
  assert(health > 0 && health <= 65536, "health.json budget");
  assert(
    files.every((f) => f.size < 25 * 1024 * 1024),
    "Individual file budget",
  );
  // Allow both weekly HTML with hydrated rows and JSON for a rolling year.
  assert(files.length <= 500 && bytes(files) <= 96 * 1024 * 1024, "Site budget");
  assert(csp && longest <= 2000 && rules <= 100, "Header budget");
}
if (import.meta.main) check(process.argv[2] ?? "dist");
