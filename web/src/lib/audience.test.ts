import { it, expect } from "vitest";
import { exclusion } from "./audience";
import { publicRankings } from "./publicRankings";
import { parseBoard } from "./weeklyData";
import { syntheticBoard } from "../../e2e/fixtures/weekly";

it("checks whole normalized identities and direct categories only", () => {
  for (const title of [
    ".xxx",
    ".XXX",
    "%2Exxx",
    "https://en.wikipedia.org/wiki/%2EXXX",
    "  Porn__Hub ",
    "Porn%20Hub",
    "Bonnie_Blue_(actress)",
  ])
    expect(exclusion(title)).toBeTruthy();
  expect(exclusion("Renamed", 574533)).toBe("page_id");
  expect(exclusion("Alias", null, ".xxx")).toBeTruthy();
  expect(exclusion("New site", null, "", ["Category:Pornographic_websites"])).toBe(
    "direct_category",
  );
  expect(exclusion("Reproductive health", null, "", ["Category:Pornographic websites"])).toBeNull();
  for (const title of [
    "XXX",
    "XXXTentacion",
    "Hentaigana",
    "Sex education",
    "Pornography addiction",
    "Sex Pistols",
    "Anatomy",
    "Human reproduction",
    "XXX (2002 film)",
    "History of pornography legislation",
    "Adam Caporn",
  ])
    expect(
      exclusion(title, null, "", ["Category:Sexuality", "Category:Films about pornography"]),
    ).toBeNull();
});
it("rebuilds eligible ranks, history, coverage, returning and new entries on future weeks", () => {
  const input = ["2026-11-02", "2026-11-09", "2026-11-16", "2026-11-23", "2026-11-30"].map(
    (d, i) => {
      const b = parseBoard(syntheticBoard(d, 3, 7));
      const top = b.records[0],
        last = b.records[2];
      if (!top || !last) throw Error();
      if (i > 0) {
        top.article_id = "Renamed";
        top.page_id = 574533;
      }
      if (i === 4) {
        last.article_id = "New arrival";
        last.page_id = 888;
      }
      return b;
    },
  );
  const before = JSON.stringify(input);
  const audit = publicRankings(input, (start) => [
    { date: start, title_key: "Reserve", rank_published: 100, views: 123, excluded: false },
    { date: start, title_key: "Pornhub", rank_published: 90, views: 156, excluded: false },
  ]);
  expect(JSON.stringify(input)).toBe(before);
  expect(audit[1]?.board.records.map((r) => r.rank)).toEqual([1, 2, 3]);
  expect(audit[1]?.board.records[0]).toMatchObject({
    article_id: "Synthetic source 2",
    previous_rank: 2,
    rank_delta: 1,
    movement: "rising",
    observed_views: 9999,
  });
  expect(audit[4]?.board.records[1]).toMatchObject({ movement: "new" });
  expect(audit[4]?.board.records[2]).toMatchObject({
    article_id: "Reserve",
    observed_views: 123,
    streak_weeks: 4,
    streak_censored: false,
    movement: "steady",
  });
  expect(publicRankings(input)[1]?.board.week.leaderboard_count).toBe(2);
  const gap = publicRankings([input[0], input[2]].filter((b) => b !== undefined));
  expect(gap[1]?.board.records[0]).toMatchObject({
    movement: "unknown",
    streak_weeks: 1,
    previous_rank: null,
  });
});
