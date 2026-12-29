import { readFileSync, readdirSync } from "node:fs";
import { join, relative } from "node:path";
import assert from "node:assert/strict";
const baseline = process.argv[2];
const files = (root) =>
  readdirSync(root, { recursive: true, encoding: "utf8", withFileTypes: true })
    .filter((e) => e.isFile())
    .map((e) => relative(root, join(e.parentPath, e.name)))
    .sort();
const expected = files(baseline);
assert.deepEqual(files("dist"), expected);
for (const path of expected)
  assert.ok(readFileSync(join(baseline, path)).equals(readFileSync(join("dist", path))), path);
console.log("Identical build:", expected.length, "files");
