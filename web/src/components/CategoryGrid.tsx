import { categories, categoryHref, topicHref } from "../lib/categories";
import type { Entry } from "../lib/contracts";
import { formatCompact } from "../lib/format";
const icons: Record<string, string> = {
  video_games: "M6 6h12q3 0 4 12l-2 1-5-4H9l-5 4-2-1Q3 6 6 6ZM6 10h4m-2-2v4m7-1h1m1-2h1",
  anime_and_manga: "M3 4h18v13H10l-6 4v-4H3ZM7 9h10M7 12h6",
  movies: "M3 10h18v11H3ZM3 10 2 6l18-4 1 4ZM6 5l3 3m3-4 3 3",
  television: "M2 7h20v13H2ZM8 2l4 5 4-5M8 22h8",
  technology: "M5 5h14v14H5ZM9 9h6v6H9ZM8 2v3m8-3v3M8 19v3m8-3v3M2 8h3m-3 8h3m14-8h3m-3 8h3",
  artificial_intelligence: "M10 2q0 10-8 10 8 0 8 10 0-10 8-10-8 0-8-10ZM19 2v6m-3-3h6",
  programming_languages: "M7 6l-6 6 6 6m10-12 6 6-6 6M14 3l-4 18",
  companies: "M3 21V3h11v18m0-14h7v14M1 21h22M6 7h5m-5 4h5m-5 4h5",
  music: "M10 17V5l11-2v12M10 17a4 3 0 1 1-8 0 4 3 0 1 1 8 0m11-2a4 3 0 1 1-8 0 4 3 0 1 1 8 0",
  sports: "M6 3h12q0 12-6 12T6 3ZM6 5H2q0 7 6 7m10-7h4q0 7-6 7m-4 3v6m-5 0h10",
  science: "M8 2h8m-6 0v7L3 21h18L14 9V2M7 15h10",
  education: "M1 9l11-6 11 6-11 6ZM5 11v6q7 6 14 0v-6m3 0v8",
  public_figures: "M16 7a4 4 0 1 1-8 0 4 4 0 1 1 8 0ZM4 21a8 7 0 0 1 16 0Z",
  historical_events: "M3 10l9-7 9 7ZM6 13v6m6-6v6m6-6v6M2 22h20",
};
export default function CategoryGrid({ leaders }: { leaders?: (key: string) => Entry[] }) {
  return (
    <div className="directory">
      {categories.map((c) => {
        const rows = leaders?.(c.key);
        return (
          <section key={c.key} className="panel">
            <h3>
              <a href={categoryHref(c.key)}>
                <svg
                  width="20"
                  height="20"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="1.7"
                  strokeLinejoin="round"
                  strokeLinecap="round"
                  aria-hidden="true"
                >
                  <path d={icons[c.key]} />
                </svg>
                {c.displayName}
                <span aria-hidden="true">›</span>
              </a>
            </h3>
            {rows &&
              (rows.length ? (
                <ol>
                  {rows.map((t) => (
                    <li key={t.slug}>
                      <a href={topicHref(t.slug)}>{t.label}</a>
                      <span className="tabular">{formatCompact(t.stats.latest_views)}</span>
                    </li>
                  ))}
                </ol>
              ) : (
                <p className="p-3 text-muted">No ranked topics</p>
              ))}
          </section>
        );
      })}
    </div>
  );
}
