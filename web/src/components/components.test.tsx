import { renderToStaticMarkup as render } from "react-dom/server";
import { it, expect } from "vitest";
import { entry, index, home } from "../lib/fixtures.test-data";
import Header from "./Header";
import Sparkline from "./Sparkline";
import ChangeBadge from "./ChangeBadge";
import RankingTable from "./RankingTable";
import HomeDashboard from "./HomeDashboard";
import StatePanel from "./StatePanel";

const topics = { ...index, size: 2, topics: [entry, { ...entry, slug: "second" }] };
it("labels the search combobox and mobile toggle", () => {
  const html = render(<Header path="/rankings/" />);
  for (const text of [
    'role="combobox"',
    'aria-expanded="false"',
    'aria-controls="results"',
    'role="listbox"',
    'aria-current="page"',
    "Toggle navigation",
  ])
    expect(html).toContain(text);
});
it("hides decorative paths and separates observations", () => {
  const html = render(<Sparkline values={[1, 2, null, 3]} change={0.1} />);
  expect(html).toContain('aria-hidden="true"');
  expect(html.match(/<path/g)).toHaveLength(2);
  expect(render(<Sparkline values={[null]} change={null} />)).toContain("—");
});
it("uses sign cues and missing markers", () => {
  expect(render(<ChangeBadge value={null} />)).toContain("—");
  expect(render(<ChangeBadge value={-0.1} />)).toContain("▼ −10.0%");
  expect(render(<ChangeBadge absolute value={5} />)).toContain("+5");
});
it("renders a keyboard sortable ranking table with scope and pagination", () => {
  const html = render(<RankingTable initial={topics} />);
  for (const s of [
    "Among 2 tracked topics · As of 20 Dec 2026",
    "—",
    'aria-sort="ascending"',
    'aria-label="Category"',
    "<button",
    'aria-label="Pages"',
    'href="/topics/sample/"',
  ])
    expect(html).toContain(s);
  const scoped = render(<RankingTable category="science" initial={topics} />);
  expect(scoped).not.toContain('aria-label="Category"');
  expect(scoped).toMatch(/aria-sort="ascending"><button>Cat. rank/);
  expect(render(<RankingTable category="movies" initial={topics} />)).toContain("No topics match");
});
it("renders status messages and a retry button", () => {
  for (const kind of ["empty", "loading", "unpublished"] as const)
    expect(render(<StatePanel kind={kind} />)).toContain('role="status"');
  expect(render(<StatePanel kind="error" retry={() => undefined} />)).toMatch(
    /role="alert".*Retry/,
  );
});
it("resolves leaderboard links and all 14 categories", () => {
  const html = render(<HomeDashboard initial={{ home: { ...home, size: 2 }, index: topics }} />);
  for (const text of [
    "tracked topics",
    "Trending",
    "Most Viewed",
    "Biggest Gainers",
    "Biggest Losers",
    "Category Highlights",
    "—",
    "/topics/sample/",
  ])
    expect(html).toContain(text);
  expect(html.match(/<h3>/g)).toHaveLength(14);
  expect(render(<HomeDashboard initial={{ home, index: topics }} />)).toContain("versions differ");
});

import TopicDetail from "./TopicDetail";
import CompareView from "./CompareView";
import { topic } from "../lib/fixtures.test-data";
import { alignComparison } from "../lib/series";
import { tooltipRows } from "./echartsRenderer";
it("links Compare from the navigation", () => {
  expect(render(<Header path="/compare/" />)).toContain('href="/compare/" aria-current="page"');
});
it("renders accessible topic metrics, links and chart controls", () => {
  const html = render(<TopicDetail slug={topic.slug} initial={topic} />);
  for (const part of [
    "—",
    topic.wiki_url,
    'target="_blank"',
    'rel="noopener noreferrer"',
    'href="/compare/?topics=sample"',
    "Old title",
    "Automatic redirects",
    'role="img"',
    'aria-label="Range"',
    'aria-label="Grain"',
    "7D",
    "30D",
    "90D",
    "1Y",
    "3Y",
    "Daily",
    "Weekly",
    "Monthly",
    "Range peak",
    "19 Dec 2026",
  ])
    expect(html).toContain(part);
  expect(
    render(<TopicDetail slug="sample" initial={{ ...topic, daily: { start: null, views: [] } }} />),
  ).toContain("No observations");
});
it("renders a comparison with raw metrics and accessible controls", () => {
  const html = render(<CompareView initial={{ index, topics: [topic] }} />);
  for (const part of [
    "—",
    "Normalized (0–100)",
    "Absolute",
    'aria-label="Mode"',
    'aria-label="Range"',
    'aria-label="Grain"',
    'aria-label="Remove sample"',
    'aria-pressed="true"',
    'aria-label="Topic comparison"',
    "Retained peak",
    "Range average",
    'role="img"',
  ])
    expect(html).toContain(part);
  expect(render(<CompareView initial={{ index, topics: [] }} />)).toContain("Choose up to three");
});
it("labels missing views, incomplete points and the first peak", () => {
  const daily = alignComparison([topic], "7d", "daily", "normalized");
  expect(tooltipRows(daily, 1)[0]).toContain("— views");
  expect(tooltipRows(daily, 2)[0]).toContain("8 views · 100.0 / 100 · Peak");
  expect(tooltipRows(daily, 3)[0]).not.toContain("Peak");
  expect(tooltipRows(alignComparison([topic], "30d", "monthly", "absolute"), 0)[0]).toContain(
    "(incomplete period)",
  );
});
