import { rules } from "./audienceRules.ts";
export function normalizeTitle(raw: string) {
  let value = raw.trim();
  if (/^https?:\/\/en\.(?:m\.)?wikipedia\.org\//i.test(value)) {
    try {
      const url = new URL(value);
      value = url.searchParams.get("title") ?? url.pathname.replace(/^\/wiki\//, "");
    } catch {
      return "";
    }
  }
  try {
    value = decodeURIComponent(value);
  } catch {
    /* Literal percent in a title */
  }
  return (
    value
      .normalize("NFKC")
      .split("#")[0]
      ?.replace(/[_\s]+/gu, " ")
      .trim()
      .replace(/^:\s*/, "")
      .toLowerCase() ?? ""
  );
}
const allowed = new Set(rules.allowTitles.map(normalizeTitle));
const blocked = new Map(
  Object.entries(rules.groups).flatMap(([code, titles]) =>
    titles.map((t) => [normalizeTitle(t), code] as const),
  ),
);
const categoryKey = (category: string) => normalizeTitle(category).replace(/^category:/, "");
const categories = new Set(rules.categories.map(categoryKey));
const evidence = new Map(
  Object.entries(rules.cachedCategories).map(([title, list]) => [normalizeTitle(title), list]),
);
export const categoryQuery = rules.categories.map((c) => "Category:" + c).join("|");
export function exclusion(
  title: string,
  id?: number | null,
  canonical = "",
  direct: string[] = [],
) {
  const names = [normalizeTitle(title), normalizeTitle(canonical)].filter(Boolean);
  if ((id && rules.allowIds.includes(id)) || names.some((n) => allowed.has(n))) return null;
  for (const name of names) {
    const code = blocked.get(name);
    if (code) return code;
  }
  if (id && rules.pageIds.includes(id)) return "page_id";
  if (
    [...direct, ...names.flatMap((n) => evidence.get(n) ?? [])].some((c) =>
      categories.has(categoryKey(c)),
    )
  )
    return "direct_category";
  return null;
}
