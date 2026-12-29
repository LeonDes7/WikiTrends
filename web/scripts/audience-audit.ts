// Offline only. Send reports outside dist and public.
import { basename, resolve } from "node:path";
import { readFileSync, writeFileSync, mkdirSync } from "node:fs";
import { createHash } from "node:crypto";
import { readSnapshot } from "../src/lib/weeklySnapshot.ts";
import { exclusion } from "../src/lib/audience.ts";
const path = process.env.WIKITRENDS_V2_SNAPSHOT;
if (!path) throw Error("Set WIKITRENDS_V2_SNAPSHOT");
const { audit, files, index } = readSnapshot(path);
const out = resolve("../.cache", "audience-" + basename(path));
mkdirSync(out, { recursive: true });
const all = audit.flatMap((a) => a.exclusions);
const removed = all.filter((e) => e.rank !== null);
const unique = new Set(removed.map((e) => e.key));
const changes = audit.flatMap((a) => a.changes);
const shifts = changes.filter((c) => c.from !== null);
const summary = [
  "# General-audience exclusion dry run",
  "",
  "Snapshot `" +
    basename(path) +
    "` • Policy SHA-256 `" +
    createHash("sha256")
      .update(readFileSync(new URL("../src/lib/audienceRules.ts", import.meta.url)))
      .digest("hex") +
    "`",
  "",
  unique.size +
    " distinct published identities excluded (" +
    new Set(removed.map((e) => e.title)).size +
    " source titles, " +
    removed.length +
    " ranked rows). Identity uses page ID where available, otherwise source title.",
  audit.filter((a) => a.exclusions.some((e) => e.rank !== null)).length +
    " of " +
    audit.length +
    " published weeks affected. " +
    index.withheld_weeks.length +
    " withheld weeks remain withheld.",
  shifts.length +
    " retained rows changed rank. " +
    (changes.length - shifts.length) +
    " replacements. " +
    (all.length - removed.length) +
    " additional exclusions encountered while filling places.",
  "The JSON audit lists every removal with reason and every changed position. A null old rank denotes a replacement from observations below the published cutoff.",
  "",
  "## Review boundaries",
  "",
  "Review all excluded names below, especially crossovers between mainstream and adult entertainment, mixed-use platforms and ambiguous redirects. A reviewed identity can be wrong after a rename. No independently labeled reference set was available to measure false positives. The policy protects explicitly allowed mainstream works, health topics and unrelated names. Exact matches can miss new titles. Historical snapshots do not supply live category membership.",
  "",
  "No extra network requests for this dry run or for weekly builds. Lookup adds scoped category fields to the existing title resolution request. Search checks known identities locally. No new service or database. Public JSON output size: " +
    [...files.values()].reduce((n, v) => n + Buffer.byteLength(v), 0) +
    " bytes. The audit is internal only.",
  "",
  "## Removed source titles and review queue",
  "",
  "| Source title | Reason | Ranked occurrences |",
  "|---|---|---:|",
  ...[...new Set(removed.map((e) => e.title))].sort().map((t) => {
    const hits = removed.filter((e) => e.title === t);
    return "| " + t + " | " + hits[0]?.reason + " | " + hits.length + " |";
  }),
  "",
  "## Weeks",
  "",
  "| Monday UTC | Removed | Refilled | Eligible displayed | Shifted | Largest gain from filtering |",
  "|---|---:|---:|---:|---:|---:|",
];
for (const { board, changes, exclusions } of audit) {
  const moved = changes.filter((c) => c.from !== null);
  if (
    board.records.some(
      (r, i) => r.rank !== i + 1 || exclusion(r.article_id, r.page_id, r.canonical_title),
    )
  )
    throw Error("Invalid filtered board");
  summary.push(
    "| " +
      [
        board.week.week_start,
        exclusions.filter((e) => e.rank !== null).length,
        changes.length - moved.length,
        board.records.length,
        moved.length,
        Math.max(0, ...moved.map((c) => (c.from ?? 0) - c.to)),
      ].join(" | ") +
      " |",
  );
}
const data = JSON.stringify(
  audit.map(({ board, changes, exclusions }) => ({
    week: board.week.week_start,
    count: board.records.length,
    changes,
    exclusions,
  })),
);
summary.push("", "Internal JSON audit size: " + Buffer.byteLength(data) + " bytes.");
writeFileSync(out + "/changes.json", data);
writeFileSync(out + "/report.md", summary.join("\n") + "\n");
console.log(out, summary.slice(4, 7));
