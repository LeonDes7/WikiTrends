import { it, expect } from "vitest";
import {
  columns,
  sortEntries,
  parseQuery,
  serializeQuery,
  search,
  filterCategory,
  paginate,
  type SortKey,
} from "./rankings";
import { entry } from "./fixtures.test-data";
const a = { ...entry, label: "Alpha", slug: "a", category: "movies" };
it("matches labels, slugs and category names with prefix priority", () => {
  const x = { ...entry, label: "An alpha", slug: "xyz" };
  expect(search([x, a], " ALPHA ")).toEqual([a, x]);
  expect(search([a, x], "sci")).toEqual([x]);
  expect(search([a, x], "yz")).toEqual([x]);
  expect(filterCategory([a, x], "movies")).toEqual([a]);
});
for (const key of Object.keys(columns) as SortKey[]) {
  it.each(["asc", "desc"] as const)("sorts " + key + " %s with stable ties", (dir) => {
    const small = { ...a, stats: { ...a.stats, [key]: 1 } };
    const tie = { ...small, slug: "b" };
    const large = { ...entry, label: "Zulu", stats: { ...entry.stats, [key]: 2 } };
    const missing = key === "label" ? [] : [{ ...entry, slug: "missing" }];
    expect(sortEntries([...missing, tie, large, small], key, dir)).toEqual([
      ...(dir === "asc" ? [small, tie, large] : [large, small, tie]),
      ...missing,
    ]);
  });
}
it("clamps pages and round trips URL state", () => {
  expect(paginate([1, 2, 3], 99, 2)).toEqual({ items: [3], page: 2, pages: 2 });
  expect(paginate([], 0, 10).page).toBe(1);
  const q = parseQuery("?q=C%2B%2B&cat=movies&sort=pct_7d&dir=desc&page=5");
  expect(q.q).toBe("C++");
  expect(parseQuery(serializeQuery(q))).toEqual(q);
  expect(parseQuery("?sort=constructor&page=0&cat=bad")).toEqual(parseQuery(""));
  expect(parseQuery("?cat=movies", "science")).toMatchObject({
    sort: "rank_category",
    cat: "science",
  });
});
