import type { Leader } from "./weeklyData";
export const weekLink = (date: string) => "/weekly/" + date + "/";
export function articleLink(row: Leader) {
  return row.resolution_status === "resolved"
    ? "/article/?" + new URLSearchParams({ titles: row.canonical_title })
    : null;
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
