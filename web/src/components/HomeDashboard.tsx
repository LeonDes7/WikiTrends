import { fetchHome, fetchIndex, useData } from "../lib/data";
import type { HomeData, IndexData } from "../lib/contracts";
import { topicHref, categoryHref, categoryByKey } from "../lib/categories";
import { formatInteger } from "../lib/format";
import StatePanel from "./StatePanel";
import UniverseBanner from "./UniverseBanner";
import Sparkline from "./Sparkline";
import ChangeBadge from "./ChangeBadge";
import CategoryGrid from "./CategoryGrid";

const boards = [
  ["trending", "Trending", "7d gain", "M2 18l8-8 4 4 8-9m-7 0h7v7"],
  ["most_viewed", "Most Viewed", "Views", "M4 20V9m8 11V3m8 17v-7"],
  ["gainers", "Biggest Gainers", "7d change", "M4 13l8-8 8 8M12 5v16"],
  ["losers", "Biggest Losers", "7d change", "M4 11l8 8 8-8M12 19V3"],
] as const;
export default function HomeDashboard({
  initial,
}: {
  initial?: { home: HomeData; index: IndexData };
}) {
  const h = useData(fetchHome, !initial),
    i = useData(fetchIndex, !initial);
  const home = initial?.home ?? (h.state.kind === "ready" ? h.state.data : null);
  const index = initial?.index ?? (i.state.kind === "ready" ? i.state.data : null);
  const status =
    [h, i].find((r) => r.state.kind === "error") ??
    [h, i].find((r) => r.state.kind === "unpublished");
  if (!home || !index)
    return (
      <>
        {status?.state.kind === "error" ? (
          <StatePanel kind="error" message={status.state.message} retry={status.retry} />
        ) : (
          <StatePanel kind={status ? "unpublished" : "loading"} />
        )}
        <h2 className="section-title">Browse categories</h2>
        <CategoryGrid />
      </>
    );
  const lookup = new Map(index.topics.map((e) => [e.slug, e]));
  const lists = [...boards.map(([k]) => home[k]), ...Object.values(home.categories)];
  if (
    home.as_of !== index.as_of ||
    home.size !== index.size ||
    lists.some((l) => l.some((s) => !lookup.has(s)))
  )
    return (
      <StatePanel
        kind="error"
        message="The leaderboard and index versions differ."
        retry={() => window.location.reload()}
      />
    );
  const resolve = (slugs: string[]) => slugs.flatMap((slug) => lookup.get(slug) ?? []);
  return (
    <>
      <div className="toolbar">
        <UniverseBanner {...index} />
        <a className="btn" href="/rankings/">
          Full rankings →
        </a>
      </div>
      <div className="boards">
        {boards.map(([key, title, metric, path]) => {
          const rows = resolve(home[key]);
          return (
            <section className="panel board" key={key}>
              <h2>
                <svg
                  width="18"
                  height="18"
                  aria-hidden="true"
                  viewBox="0 0 24 24"
                  stroke="currentColor"
                  strokeWidth="2.5"
                  fill="none"
                >
                  <path d={path} />
                </svg>
                {title}
              </h2>
              {rows.length ? (
                <table aria-label={title}>
                  <thead>
                    <tr>
                      <th>#</th>
                      <th>Topic</th>
                      <th>{metric}</th>
                      <th>Last 30d</th>
                    </tr>
                  </thead>
                  <tbody>
                    {rows.map((t, n) => (
                      <tr key={t.slug}>
                        <td>{n + 1}</td>
                        <td>
                          <div className="identity">
                            <a href={topicHref(t.slug)}>{t.label}</a>
                            <a className="pill" href={categoryHref(t.category)}>
                              {categoryByKey(t.category)?.displayName}
                            </a>
                          </div>
                        </td>
                        <td>
                          {key === "most_viewed" ? (
                            formatInteger(t.stats.latest_views)
                          ) : key === "trending" ? (
                            <ChangeBadge absolute value={t.stats.delta_7d} />
                          ) : (
                            <ChangeBadge value={t.stats.pct_7d} />
                          )}
                        </td>
                        <td>
                          <Sparkline values={t.sparkline} change={t.stats.pct_7d} />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              ) : (
                <StatePanel kind="empty" />
              )}
            </section>
          );
        })}
      </div>
      <h2 className="section-title">Category Highlights</h2>
      <CategoryGrid leaders={(key) => resolve(home.categories[key] ?? [])} />
    </>
  );
}
