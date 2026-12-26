import { useMemo, useRef, useState } from "react";
import type { Board, Leader } from "../lib/weeklyData";
import { articleLink, compareLink } from "../lib/weeklyLinks";
import { movement, number } from "../lib/weeklyFormat";
const size = 100;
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
        <span>{name}</span>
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
        <span>New entries</span>
        <strong>
          {unknown ? (fresh ? "At least " + fresh : "Unavailable") : number.format(fresh)}
        </strong>
        <small>{unknown ? "Limited rank history" : "New to the ranking"}</small>
      </div>
      <div>
        <span>Ranked articles</span>
        <strong>{number.format(records.length)}</strong>
        <small>Across all pages</small>
      </div>
    </section>
  );
}
export default function WeeklyTable({ board }: { board: Board }) {
  const { records } = board;
  const [page, setPage] = useState(0);
  const [query, setQuery] = useState("");
  const [sort, setSort] = useState<Key>("rank");
  const [asc, setAsc] = useState(true);
  const region = useRef<HTMLDivElement>(null);
  const matches = useMemo(() => {
    const q = query.trim().toLowerCase().replaceAll("_", " ");
    return records
      .filter((r) => title(r).toLowerCase().includes(q))
      .sort((a, b) => {
        if (sort === "title") return (asc ? 1 : -1) * title(a).localeCompare(title(b), "en");
        const x = a[sort],
          y = b[sort];
        if (x === null || y === null) return Number(x === null) - Number(y === null);
        return (asc ? 1 : -1) * (x - y);
      });
  }, [records, query, sort, asc]);
  const pages = Math.ceil(matches.length / size);
  const rows = matches.slice(page * size, (page + 1) * size);
  const comparison = useMemo(() => compareLink(records), [records]);
  function go(i: number, keepColumn = false) {
    setPage(i);
    region.current?.scrollTo(keepColumn ? region.current.scrollLeft : 0, 0);
  }
  return (
    <section>
      <Summary records={records} />
      <div className="week-tools">
        <input
          type="search"
          aria-label="Filter by article title"
          placeholder="Filter by article title…"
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
        {pages > 1 && (
          <nav aria-label="Ranking pages">
            {(
              [
                ["First", 0],
                ["Previous", page - 1],
                ["Next", page + 1],
                ["Last", pages - 1],
              ] as const
            ).map(([label, i]) => (
              <button
                key={label}
                className="btn"
                aria-label={label + " page"}
                disabled={i === page || i < 0 || i >= pages}
                onClick={() => go(i)}
              >
                {label}
              </button>
            ))}
          </nav>
        )}
      </div>
      <div
        ref={region}
        className="week-scroll"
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
                  <th scope="row">{row.rank}</th>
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
                    {row.streak_censored ? "At least " : ""}
                    {row.streak_weeks}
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
