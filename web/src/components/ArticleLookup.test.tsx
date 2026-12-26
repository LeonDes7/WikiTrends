import { renderToStaticMarkup as render } from "react-dom/server";
import { expect, it } from "vitest";
import ArticleLookup, { Controls, FailurePanel, SearchResults } from "./ArticleLookup";
import ArticleChart from "./ArticleChart";
import { LookupFailure } from "../lib/lookup";
import { buckets, day, type ArticleSeries } from "../lib/articleSeries";

it("renders the search disclosure without chart code or article requests", () => {
  const html = render(<ArticleLookup />);
  expect(html).toContain("IP address");
  expect(html).toContain("Search English Wikipedia");
  expect(html).not.toContain("canvas");
});
it("offers retry only for temporary failures and a longer range for no views", () => {
  for (const kind of [
    "not_found",
    "no_views",
    "rate_limited",
    "unavailable",
    "network",
    "invalid",
    "too_large",
  ] as const) {
    const html = render(
      <FailurePanel
        title="Example"
        error={new LookupFailure(kind)}
        retry={() => {}}
        longer={() => {}}
      />,
    );
    expect(html.includes("Retry")).toBe(["network", "unavailable", "rate_limited"].includes(kind));
    expect(html.includes("longer range")).toBe(kind === "no_views");
    expect(html).toContain("https://en.wikipedia.org/w/index.php?title=Example");
    expect(html.includes("connection")).toBe(kind === "network");
  }
});
it("shows paging and comparison controls", () => {
  for (const nextOffset of [null, 10]) {
    const html = render(
      <SearchResults
        results={{ text: "q", titles: ["A"], nextOffset }}
        more={() => {}}
        choose={() => {}}
      />,
    );
    expect(html.includes("Load more")).toBe(nextOffset !== null);
    expect(html.includes("All results shown")).toBe(nextOffset === null);
  }
  const html = render(
    <Controls
      selection={{ titles: ["A", "B"], range: "1y", mode: "normalized" }}
      change={() => {}}
    />,
  );
  expect(html).toContain('aria-pressed="true">Normalized');
  expect(html).toContain("Absolute");
});
it("renders the accessible normalized table with observed counts and gaps", () => {
  const t = Date.UTC(2024, 1, 28);
  const a: ArticleSeries = {
    title: "Example",
    requested: "Example",
    pageId: 4,
    redirected: false,
    granularity: "monthly",
    start: "2024-02-28",
    end: "2024-03-31",
    agent: "user",
    access: "all-access",
    fetchedAt: "2024-04-01",
    points: buckets(
      t,
      t + 32 * day,
      "monthly",
      new Map(Array.from({ length: 33 }, (_, i) => [t + i * day, 1])),
    ),
  };
  const html = render(
    <ArticleChart
      articles={[a]}
      selection={{ titles: ["Example"], range: "3y", mode: "normalized" }}
    />,
  );
  for (const text of [
    "<table",
    "Partial",
    "2 / 2",
    "31 / 31",
    "Complete",
    "100.0",
    "2024-02-01",
    "2024-03-01",
    "Example",
    "—",
  ])
    expect(html).toContain(text);
});
