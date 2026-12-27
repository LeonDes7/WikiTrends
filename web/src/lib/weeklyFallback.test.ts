import { expect, test } from "vitest";
import { articleLink } from "./weeklyLinks";
const row = {
  article_id: "Grand_Theft_Auto_IV",
  canonical_title: "",
  page_id: null,
  resolution_status: "unresolved",
} as const;
test("a replacement opens a single article without inventing a page ID", () => {
  expect(articleLink(row)).toBe("/article/?titles=Grand+Theft+Auto+IV");
  expect(articleLink({ ...row, article_id: "A_&_B?mode=normalized" })).toBe(
    "/article/?titles=A+%26+B%3Fmode%3Dnormalized",
  );
  expect(
    articleLink({
      ...row,
      resolution_status: "resolved",
      page_id: 42,
      canonical_title: "Canonical name",
    }),
  ).toBe("/article/?titles=Canonical+name");
});
test("invalid, multi-title and excluded candidates stay unlinked", () => {
  for (const article_id of ["___", "A|B", ".XXX", "a".repeat(256), "A#B"])
    expect(articleLink({ ...row, article_id })).toBeNull();
  expect(articleLink({ ...row, canonical_title: ".XXX" })).toBeNull();
});
