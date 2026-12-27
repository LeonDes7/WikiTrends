import { useMemo, useRef, useState } from "react";
import type { Board, Leader } from "../lib/weeklyData";
import { articleLink, compareLink } from "../lib/weeklyLinks";
import { movement, number } from "../lib/weeklyFormat";
const filters = ["all", "rising", "falling", "new", "returning"] as const;
const hints = {
  rank: "Position in the full weekly ranking",
  title: "Article title on English Wikipedia",
  observed_views: "Views counted on days the article appeared in the daily top 1,000",
  rank_delta: "Change in position since the previous week",
  observed_days: "Days the article appeared in the daily top 1,000",
  best_daily_rank: "Highest position on any observed day",
  avg_daily_rank: "Average position across observed days",
  streak_weeks: "Consecutive ranked weeks. A plus sign means the streak may be longer.",
};
function Icon({ path }: { path: string }) {
  return (
    <svg
      aria-hidden="true"
      width="17"
      height="17"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d={path} />
    </svg>
  );
}

const columns = [
  ["rank", "Rank"],
  ["title", "Article"],
  ["observed_views", "Observed views"],
  ["rank_delta", "Rank change"],
  ["observed_days", "Days"],
  ["best_daily_rank", "Best daily rank"],
  ["avg_daily_rank", "Avg. daily rank"],
  ["streak_weeks", "Streak (weeks)"],
] as const;
type Key = (typeof columns)[number][0];
const title = (r: Leader) => (r.canonical_title || r.article_id).replaceAll("_", " ");
function Movement({ row }: { row: Leader }) {
  const delta = row.rank_delta;
  const labels = {
    new: "NEW",
    returning: "Back",
    unknown: "N/A",
    steady: "—",
    rising: "↑ " + delta,
    falling: "↓ " + Math.abs(delta ?? 0),
  };
  const label = movement(row);
  return (
    <span className={"move " + row.movement} title={label}>
      <span aria-hidden="true">
        {delta === null && ["rising", "falling"].includes(row.movement)
          ? "N/A"
          : labels[row.movement]}
      </span>
      <span className="sr-only">{label}</span>
    </span>
  );
}
function Summary({ records }: { records: Leader[] }) {
  const first = records[0];
  const riser = records.reduce<Leader | undefined>(
    (best, r) =>
      r.movement === "rising" && (r.rank_delta ?? 0) > (best?.rank_delta ?? 0) ? r : best,
    undefined,
  );
  const fresh = records.filter((r) => r.movement === "new").length;
  const unknown = records.some((r) => r.movement === "unknown");
  function metric(name: string, row: Leader | undefined, value: string) {
    const link = row && articleLink(row);
    const content = (
      <>
        <span>
          <Icon
            path={
              name === "Biggest riser" ? "M4 17l6-6 4 4 7-9M14 6h7v7" : "M4 20V11M12 20V4M20 20V8"
            }
          />
          {name}
        </span>
        <strong>{row ? title(row) : "Unavailable"}</strong>
        <small>{value}</small>
      </>
    );
    return link ? <a href={link}>{content}</a> : <div>{content}</div>;
  }
  return (
    <section className="week-metrics" aria-label="Week highlights">
      {metric(
        "Most viewed article",
        first,
        first ? number.format(first.observed_views) + " observed views" : "No records",
      )}
      {metric(
        "Biggest riser",
        riser,
        riser?.rank_delta
          ? "↑ " + number.format(riser.rank_delta) + " positions"
          : unknown
            ? "Limited rank history"
            : "No gains recorded",
      )}
      <div>
        <span>
          <Icon path="M12 3v18M3 12h18" />
          New entries
        </span>
        <strong>
          {unknown ? (fresh ? "At least " + fresh : "Unavailable") : number.format(fresh)}
        </strong>
        <small>
          {unknown
            ? "Limited rank history"
            : records.length
              ? Number(((100 * fresh) / records.length).toFixed(1)) + "% of ranked articles"
              : "No records"}
        </small>
      </div>
      <div>
        <span>
          <Icon path="M8 6h13M8 12h13M8 18h13M3 6h.5M3 12h.5M3 18h.5" />
          Ranked articles
        </span>
        <strong>{number.format(records.length)}</strong>
        <small>Across all pages</small>
      </div>
    </section>
  );
}
export default function WeeklyTable({ board }: { board: Board }) {
  const { records } = board;
  const [filter, setFilter] = useState<(typeof filters)[number]>("all");
  const [size, setSize] = useState(100);
  const [highlights, setHighlights] = useState(false);
  const [expanded, setExpanded] = useState(false);
  const [page, setPage] = useState(0);
  const [query, setQuery] = useState("");
  const [sort, setSort] = useState<Key>("rank");
  const [asc, setAsc] = useState(true);
  const region = useRef<HTMLDivElement>(null);
  const matches = useMemo(() => {
    const q = query.trim().toLowerCase().replaceAll("_", " ");
    return records
      .filter(
        (r) => (filter === "all" || r.movement === filter) && title(r).toLowerCase().includes(q),
      )
      .sort((a, b) => {
        if (sort === "title") return (asc ? 1 : -1) * title(a).localeCompare(title(b), "en");
        const x = a[sort],
          y = b[sort];
        if (x === null || y === null) return Number(x === null) - Number(y === null);
        return (asc ? 1 : -1) * (x - y);
      });
  }, [records, query, sort, asc, filter]);
  const pages = Math.ceil(matches.length / size);
  const start = Math.max(0, Math.min(page - 1, pages - 3));
  const rows = matches.slice(page * size, (page + 1) * size);
  const comparison = useMemo(() => compareLink(records), [records]);
  function go(i: number, keepColumn = false) {
    setPage(i);
    region.current?.scrollTo(keepColumn ? region.current.scrollLeft : 0, 0);
  }
  return (
    <section className="week-board">
      <button
        className="week-toggle"
        aria-expanded={highlights}
        onClick={() => setHighlights(!highlights)}
      >
        {highlights ? "▾" : "▸"} Week highlights
      </button>
      <Summary records={records} />
      <div className="week-tools">
        <div className="week-filters" role="group" aria-label="Rank movement">
          {filters.map((f) => (
            <button
              key={f}
              aria-pressed={filter === f}
              onClick={() => {
                setFilter(f);
                go(0);
              }}
            >
              {f === "all" ? "All articles" : f[0]?.toUpperCase() + f.slice(1)}
            </button>
          ))}
        </div>
        <input
          type="search"
          aria-label="Filter by article title"
          placeholder="Filter titles…"
          value={query}
          onChange={(e) => {
            setQuery(e.target.value);
            go(0);
          }}
        />
        {comparison && (
          <a className="btn" href={comparison}>
            Compare top 3
          </a>
        )}
        {query && (
          <button
            className="btn"
            onClick={() => {
              setQuery("");
              go(0);
            }}
          >
            Clear
          </button>
        )}
        <button
          className="btn week-extra"
          aria-expanded={expanded}
          onClick={() => {
            setExpanded(!expanded);
            go(page);
          }}
        >
          {expanded ? "Fewer columns" : "More columns →"}
        </button>
      </div>
      <div className="week-pages">
        <span role="status">
          {pages
            ? "Page " +
              (page + 1) +
              " of " +
              pages +
              " · " +
              number.format(matches.length) +
              " results"
            : records.length
              ? "No matching articles"
              : "No ranked articles"}
        </span>

        <label>
          Rows{" "}
          <select
            aria-label="Rows per page"
            value={size}
            onChange={(e) => {
              setSize(Number(e.target.value));
              go(0);
            }}
          >
            {[25, 50, 100].map((n) => (
              <option key={n}>{n}</option>
            ))}
          </select>
        </label>
        {pages > 1 && (
          <nav aria-label="Ranking pages">
            <button
              className="btn"
              aria-label="Previous page"
              disabled={!page}
              onClick={() => go(page - 1)}
            >
              ‹
            </button>
            {Array.from({ length: pages }, (_, i) => {
              if (i !== 0 && i !== pages - 1 && (i < start || i >= start + 3)) {
                return i === start - 1 || i === start + 3 ? (
                  <span key={i} aria-hidden="true">
                    …
                  </span>
                ) : null;
              }
              return (
                <button
                  className="btn"
                  key={i}
                  aria-label={
                    i === 0
                      ? "First page, 1"
                      : i === pages - 1
                        ? "Last page, " + pages
                        : "Page " + (i + 1)
                  }
                  aria-current={page === i ? "page" : undefined}
                  onClick={() => go(i)}
                >
                  {i + 1}
                </button>
              );
            })}
            <button
              className="btn"
              aria-label="Next page"
              disabled={page === pages - 1}
              onClick={() => go(page + 1)}
            >
              ›
            </button>
          </nav>
        )}
      </div>
      {expanded && (
        <small className="week-hint">Swipe across the table for daily ranks and streaks →</small>
      )}
      <div
        ref={region}
        className={expanded ? "week-scroll expanded" : "week-scroll"}
        role="region"
        tabIndex={0}
        aria-label="Weekly rankings, scroll for more columns"
      >
        <table>
          <caption className="sr-only">English Wikipedia · Week of {board.week.week_start}</caption>
          <thead>
            <tr>
              {columns.map(([key, label]) => (
                <th
                  scope="col"
                  key={key}
                  aria-sort={sort === key ? (asc ? "ascending" : "descending") : undefined}
                >
                  <button
                    title={hints[key]}
                    onClick={() => {
                      setAsc(
                        key === sort
                          ? !asc
                          : key === "rank" || key === "title" || key.includes("daily_rank"),
                      );
                      setSort(key);
                      go(0, true);
                    }}
                  >
                    {label}
                    <span aria-hidden="true">{sort === key ? (asc ? " ↑" : " ↓") : " ↕"}</span>
                  </button>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => {
              const url = articleLink(row);
              return (
                <tr key={row.rank}>
                  <th scope="row" data-rank={row.rank}>
                    {row.rank}
                  </th>
                  <td>
                    {url ? (
                      <a href={url}>{title(row)}</a>
                    ) : (
                      <>
                        {title(row)} <small>(unresolved)</small>
                      </>
                    )}
                  </td>
                  <td>{number.format(row.observed_views)}</td>
                  <td>
                    <Movement row={row} />
                  </td>
                  <td>{row.observed_days}</td>
                  <td>{row.best_daily_rank}</td>
                  <td>{row.avg_daily_rank.toFixed(1)}</td>
                  <td>
                    {row.streak_censored ? (
                      <span title={"At least " + row.streak_weeks + " consecutive weeks"}>
                        <span aria-hidden="true">{row.streak_weeks}+</span>
                        <span className="sr-only">At least {row.streak_weeks}</span>
                      </span>
                    ) : (
                      row.streak_weeks
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}
