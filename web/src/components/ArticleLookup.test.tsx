import { Metrics } from "./ComparisonCards";
import { renderToStaticMarkup as render } from "react-dom/server";
import { expect, it } from "vitest";
import ArticleLookup, {
  loadComparison,
  Controls,
  FailurePanel,
  SearchResults,
} from "./ArticleLookup";
import ArticleChart from "./ArticleChart";
import { LookupFailure } from "../lib/lookup";
import { buckets, day, type ArticleSeries } from "../lib/articleSeries";

it("preserves successes on either side of a failed title and retries only that title", async () => {
  const titles = ["First", "Broken", "Last"];
  const results = await loadComparison(titles, async (title) => {
    if (title === "Broken") throw new LookupFailure("network");
    return title;
  });
  expect(
    [...results.values()].map((r) => (r.status === "fulfilled" ? r.value : r.reason.kind)),
  ).toEqual(["First", "network", "Last"]);
  const calls: string[] = [];
  const recovered = await loadComparison(
    titles,
    async (t) => {
      calls.push(t);
      return t;
    },
    results,
    "Broken",
  );
  expect(calls).toEqual(["Broken"]);
  expect([...recovered.values()]).toEqual(titles.map((value) => ({ status: "fulfilled", value })));
});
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
    expect(html).not.toContain("Load more");
    expect(html.includes("Next page")).toBe(nextOffset !== null);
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
  const metrics = render(<Metrics article={a} />);
  expect(metrics).toContain("Peak month");
  expect(metrics.match(/<dd>31<\/dd>/g)).toHaveLength(3);
  expect(
    render(<Metrics article={{ ...a, points: a.points.slice(0, 1) }} />).match(/<dd>—<\/dd>/g),
  ).toHaveLength(3);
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

it("limits article suggestions to ten rows", () => {
  const titles = Array.from({ length: 21 }, (_, i) => "Entry " + (i + 1));
  const html = render(
    <SearchResults
      results={{ text: "q", titles, nextOffset: null }}
      more={() => {}}
      choose={() => {}}
    />,
  );
  expect(html.match(/<li>/g)).toHaveLength(10);
  expect(html).not.toContain("Entry 11");
  expect(html).toContain("Search results page");
});
