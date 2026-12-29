import { useEffect, useState } from "react";
import { categories, categoryHref, categoryByKey, topicHref } from "../lib/categories";
import { fetchIndex, useData } from "../lib/data";
import type { IndexData } from "../lib/contracts";
import {
  columns,
  parseQuery,
  serializeQuery,
  sortEntries,
  filterCategory,
  search,
  paginate,
  type Query,
  type SortKey,
} from "../lib/rankings";
import { formatInteger } from "../lib/format";
import ChangeBadge from "./ChangeBadge";
import UniverseBanner from "./UniverseBanner";
import Sparkline from "./Sparkline";
import StatePanel from "./StatePanel";

export default function RankingTable({
  category = "",
  initial,
}: {
  category?: string;
  initial?: IndexData;
}) {
  const { state, retry } = useData(fetchIndex, !initial);
  const data = initial ?? (state.kind === "ready" ? state.data : null);
  const [query, setQuery] = useState(() => parseQuery("", category));
  useEffect(() => {
    function sync() {
      setQuery(parseQuery(location.search, category));
    }
    sync();
    window.addEventListener("popstate", sync);
    return () => window.removeEventListener("popstate", sync);
  }, [category]);
  if (!data)
    return state.kind === "error" ? (
      <StatePanel kind="error" message={state.message} retry={retry} />
    ) : (
      <StatePanel kind={state.kind === "unpublished" ? "unpublished" : "loading"} />
    );
  const { q, cat, sort, dir } = query;
  const rows = sortEntries(search(filterCategory(data.topics, cat), q), sort, dir);
  const { items, page, pages } = paginate(rows, query.page, 50);
  function update(patch: Partial<Query>) {
    const next = { ...query, page: 1, ...patch };
    setQuery(next);
    const url = serializeQuery(next);
    if ("q" in patch) history.replaceState(null, "", url);
    else history.pushState(null, "", url);
  }
  const keys: SortKey[] = (Object.keys(columns) as SortKey[]).filter(
    (k) => k !== "rank_category" && k !== "rank_all",
  );
  keys.unshift(category ? "rank_category" : "rank_all");
  keys.push(category ? "rank_all" : "rank_category");
  return (
    <>
      <UniverseBanner {...data} category={cat} />
      <div className="filters">
        <input
          type="search"
          aria-label="Filter topics"
          placeholder="Filter topics…"
          value={q}
          onChange={(e) => update({ q: e.target.value })}
        />
        {!category && (
          <select
            aria-label="Category"
            value={cat}
            onChange={(e) => update({ cat: e.target.value })}
          >
            <option value="">All categories</option>
            {categories.map((c) => (
              <option key={c.key} value={c.key}>
                {c.displayName}
              </option>
            ))}
          </select>
        )}
        <span className="text-muted tabular">{formatInteger(rows.length)} results</span>
      </div>
      {!items.length ? (
        <StatePanel kind="empty" />
      ) : (
        <div className="panel scroll" tabIndex={0} role="region" aria-label="Scrollable rankings">
          <table aria-label="Topic rankings">
            <thead>
              <tr>
                {keys.map((key) => (
                  <th
                    scope="col"
                    key={key}
                    aria-sort={sort === key ? (dir === "asc" ? "ascending" : "descending") : "none"}
                  >
                    <button
                      onClick={() =>
                        update({
                          sort: key,
                          dir:
                            key === sort
                              ? dir === "asc"
                                ? "desc"
                                : "asc"
                              : key === "label" || key.startsWith("rank")
                                ? "asc"
                                : "desc",
                        })
                      }
                    >
                      {columns[key]}{" "}
                      <span aria-hidden="true">
                        {sort === key ? (dir === "asc" ? "↑" : "↓") : "↕"}
                      </span>
                    </button>
                  </th>
                ))}
                <th>Last 30d</th>
              </tr>
            </thead>
            <tbody>
              {items.map((t) => (
                <tr key={t.slug}>
                  {keys.map((k) => (
                    <td key={k}>
                      {k === "label" ? (
                        <div className="identity">
                          <a href={topicHref(t.slug)}>{t.label}</a>
                          {!category && (
                            <a className="pill" href={categoryHref(t.category)}>
                              {categoryByKey(t.category)?.displayName}
                            </a>
                          )}
                        </div>
                      ) : k.startsWith("pct") || k === "delta_7d" ? (
                        <ChangeBadge value={t.stats[k]} absolute={k === "delta_7d"} />
                      ) : (
                        formatInteger(t.stats[k])
                      )}
                    </td>
                  ))}
                  <td>
                    <Sparkline values={t.sparkline} change={t.stats.pct_7d} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <nav aria-label="Pages" className="pagination tabular">
        <button className="btn" disabled={page === 1} onClick={() => update({ page: page - 1 })}>
          ← Previous
        </button>
        <span aria-live="polite">
          Page {page} of {pages}
        </span>
        <button
          className="btn"
          disabled={page === pages}
          onClick={() => update({ page: page + 1 })}
        >
          Next →
        </button>
      </nav>
    </>
  );
}
