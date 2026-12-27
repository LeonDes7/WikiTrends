import { Picture, Player } from "./WeeklyArt";

import { chartPoints, type ArticleSeries } from "../lib/articleSeries";
import { formatInteger } from "../lib/format";
import { serialize } from "../lib/articleCompare";

function stats(article: ArticleSeries) {
  const { points, summary } = chartPoints(article);
  const valid = points.filter((p) => p.views !== null);
  const total = valid.length ? valid.reduce((sum, p) => sum + (p.views ?? 0), 0) : null;
  const period = { daily: "day", weekly: "week", monthly: "month" }[article.granularity];
  return { period, total, summary, count: valid.length, length: points.length };
}
export function Metrics({
  article,
  illustrated = false,
}: {
  article: ArticleSeries;
  illustrated?: boolean;
}) {
  const { period, total, summary, count, length } = stats(article);
  return (
    <div className="stats-block">
      <dl className="article-stats">
        <div>
          <dt>Views{illustrated && <Picture kind="books" />}</dt>
          <dd>{formatInteger(total)}</dd>
        </div>
        <div>
          <dt>
            Avg / {period}
            {illustrated && <Picture kind="stars" />}
          </dt>
          <dd>{formatInteger(summary.average)}</dd>
        </div>
        <div>
          <dt>
            Peak {period}
            {illustrated && <Picture kind="trophy" />}
          </dt>
          <dd>{formatInteger(summary.peakViews)}</dd>
        </div>
      </dl>
      {count !== length && (
        <small>
          Complete periods: {count} of {length}.
        </small>
      )}
    </div>
  );
}

export function ComparisonSummary({ articles }: { articles: ArticleSeries[] }) {
  return (
    <details className="min-w-0">
      <summary className="cursor-pointer text-accent">Compare statistics</summary>
      <div className="overflow-auto" role="region" aria-label="Comparison statistics" tabIndex={0}>
        <table className="w-full text-left">
          <caption>Absolute views for complete periods only ({articles[0]?.granularity})</caption>
          <thead>
            <tr>
              {["Article", "Periods", "Views", "Average", "Peak", "Peak start (UTC)"].map((h) => (
                <th key={h} scope="col">
                  {h}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {articles.map((a) => {
              const { count, length, total, summary } = stats(a);
              return (
                <tr key={a.title}>
                  <th scope="row">{a.title}</th>
                  <td>
                    {count} / {length}
                  </td>
                  <td>{formatInteger(total)}</td>
                  <td>{formatInteger(summary.average)}</td>
                  <td>{formatInteger(summary.peakViews)}</td>
                  <td>{summary.peakDate ?? "—"}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </details>
  );
}

const examples = [
  ["Technology", "Nvidia", "AMD", "Apple Inc.", "Microsoft", "ChatGPT", "Gemini (chatbot)"],
  ["Entertainment", "Marvel Comics", "DC Comics", "Minecraft", "Roblox", "PlayStation", "Xbox"],
  [
    "Sports",
    "Lionel Messi",
    "Cristiano Ronaldo",
    "National Basketball Association",
    "National Football League",
    "Scuderia Ferrari",
    "Mercedes-Benz in Formula One",
  ],
] as const;
const short: Record<string, string> = {
  Nvidia: "NVIDIA",
  "Apple Inc.": "Apple",
  "Gemini (chatbot)": "Gemini",
  "National Basketball Association": "NBA",
  "National Football League": "NFL",
  "Scuderia Ferrari": "Ferrari",
  "Mercedes-Benz in Formula One": "Mercedes",
};
export function Examples() {
  return (
    <section className="examples">
      <h2>Try a comparison</h2>
      <p className="text-muted">Explore the last 30 days of English Wikipedia pageviews.</p>
      <div className="compare-grid">
        {examples.map(([group, ...titles]) => (
          <div key={group} className="example-group">
            <h3>
              <Picture
                kind={group === "Technology" ? "rocket" : group === "Sports" ? "trophy" : "stars"}
              />
              {group}
            </h3>
            {[0, 2, 4].map((i) => {
              const pair = titles.slice(i, i + 2);
              const [left = "", right = ""] = pair;
              return (
                <a
                  key={i}
                  href={
                    "/article/?compare=1&" +
                    serialize({ titles: pair, range: "30d", mode: "absolute" })
                  }
                >
                  <span>
                    {short[left] ?? left} <span className="text-muted">vs</span>{" "}
                    {short[right] ?? right}
                  </span>
                  <span aria-hidden="true">→</span>
                </a>
              );
            })}
          </div>
        ))}
      </div>
    </section>
  );
}

export function EmptyCard({
  slot,
  choose,
  active,
  disabled,
}: {
  slot: number;
  choose: () => void;
  active: boolean;
  disabled: boolean;
}) {
  return (
    <button
      type="button"
      className="pick-card"
      data-slot={slot}
      aria-expanded={active}
      disabled={disabled}
      onClick={choose}
    >
      <Player slot={slot} />
      <span>
        Article {slot + 1}
        {slot === 2 ? " · Optional" : ""}
      </span>
      <strong>
        <span aria-hidden="true">＋</span>{" "}
        {slot === 2 ? "Add another article" : "Choose an article"}
      </strong>
    </button>
  );
}
