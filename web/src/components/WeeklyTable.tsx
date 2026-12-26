import { useState } from "react";
import type { Board } from "../lib/weeklyData";
import { articleLink, compareLink } from "../lib/weeklyLinks";
import { movement, number } from "../lib/weeklyFormat";
const size = 100;
export default function WeeklyTable({ board }: { board: Board }) {
  const [page, setPage] = useState(0);
  const { records } = board;
  const rows = records.slice(page * size, (page + 1) * size);
  const comparison = compareLink(records);
  return (
    <section>
      <div className="week-nav">
        {comparison && (
          <a className="btn" href={comparison}>
            Compare top 3
          </a>
        )}
        <span role="status">
          {rows.length
            ? "Ranks " +
              rows[0]?.rank +
              "–" +
              rows.at(-1)?.rank +
              " of " +
              number.format(records.length)
            : "No ranked articles"}
        </span>
        {records.length > size && (
          <>
            <button className="btn" disabled={page === 0} onClick={() => setPage(page - 1)}>
              Previous page
            </button>
            <button
              className="btn"
              disabled={(page + 1) * size >= records.length}
              onClick={() => setPage(page + 1)}
            >
              Next page
            </button>
          </>
        )}
      </div>
      <div
        className="week-scroll"
        role="region"
        tabIndex={0}
        aria-label="Weekly rankings, scroll for more columns"
      >
        <table>
          <caption>English Wikipedia · Week of {board.week.week_start}</caption>
          <thead>
            <tr>
              {[
                "Rank",
                "Article",
                "Observed views",
                "Movement",
                "Observed days",
                "Best daily rank",
                "Avg. daily rank",
                "Streak (weeks)",
              ].map((label) => (
                <th key={label} scope="col">
                  {label}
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
                      <a href={url}>{row.canonical_title.replaceAll("_", " ")}</a>
                    ) : (
                      <>
                        {row.article_id.replaceAll("_", " ")} <small>(unresolved)</small>
                      </>
                    )}
                  </td>
                  <td>{number.format(row.observed_views)}</td>
                  <td>{movement(row)}</td>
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
