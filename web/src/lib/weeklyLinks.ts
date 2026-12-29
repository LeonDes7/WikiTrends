import { exclusion } from "./audience.ts";
import { maxTitleLength } from "./lookupTransport.ts";
import type { Leader } from "./weeklyData";
export const weekLink = (date: string) => "/weekly/" + date + "/";

// A replacement below the export cutoff may have observations but no saved ID.
// Resolve it through the same policy-checked lookup as a typed article title.
// Never infer historical page IDs from a later week or mutate the leaderboard.
export function articleLink(
  row: Pick<Leader, "article_id" | "canonical_title" | "page_id" | "resolution_status">,
) {
  const resolved = row.resolution_status === "resolved";
  const title = resolved
    ? row.canonical_title
    : row.article_id.replaceAll("_", " ").trim().normalize("NFC");
  if (
    !title ||
    title.length > maxTitleLength ||
    /[|#<>[\]{}]/u.test(title) ||
    exclusion(row.article_id, row.page_id, row.canonical_title)
  )
    return null;
  return "/article/?" + new URLSearchParams({ titles: title });
}
export function compareLink(rows: Leader[]) {
  const titles = [
    ...new Set(
      rows
        .filter((r) => r.resolution_status === "resolved")
        .map((r) => r.canonical_title.replaceAll("_", " ").trim().normalize("NFC")),
    ),
  ].slice(0, 3);
  return titles.length === 3
    ? "/article/?" + new URLSearchParams({ titles: titles.join("|"), range: "30d" })
    : null;
}
