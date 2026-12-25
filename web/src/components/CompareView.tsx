import { useEffect, useState, useMemo, type ReactNode } from "react";
import { fetchIndex, fetchTopic, useData, type DataState } from "../lib/data";
import type { TopicData, IndexData } from "../lib/contracts";
import { parseCompare, serializeCompare, type Comparison } from "../lib/compare";
import { search, sortEntries } from "../lib/rankings";
import { topicHref, categoryByKey } from "../lib/categories";
import { formatInteger as count, formatDate } from "../lib/format";
import { alignComparison, type ChartData } from "../lib/series";
import TrendChart, { ChartControls, colors } from "./TrendChart";
import ChangeBadge from "./ChangeBadge";
import StatePanel from "./StatePanel";
import UniverseBanner from "./UniverseBanner";

type Line = ChartData["series"][number];
const metrics: [string, (line: Line) => ReactNode][] = [
  ["Category", (s) => categoryByKey(s.topic.category)?.displayName ?? s.topic.category],
  ["Latest views", (s) => count(s.topic.stats.latest_views)],
  ["Overall rank", (s) => count(s.topic.stats.rank_all)],
  ["Category rank", (s) => count(s.topic.stats.rank_category)],
  ["7D growth", (s) => <ChangeBadge value={s.topic.stats.pct_7d} />],
  ["30D growth", (s) => <ChangeBadge value={s.topic.stats.pct_30d} />],
  ["YoY growth", (s) => <ChangeBadge value={s.topic.stats.pct_yoy} />],
  ["Range average", (s) => count(s.summary.average)],
  ["Range peak", (s) => count(s.summary.peakViews)],
  ["Range peak date", (s) => formatDate(s.summary.peakDate)],
  ["Retained daily average", (s) => count(s.topic.stats.avg_daily)],
  ["Retained peak", (s) => count(s.topic.stats.peak_views)],
  ["Retained peak date", (s) => formatDate(s.topic.stats.peak_date)],
];
function Summary({ data }: { data: ChartData }) {
  return (
    <div className="panel scroll mt-4" role="region" aria-label="Comparison summary" tabIndex={0}>
      <table className="comparison" aria-label="Topic comparison">
        <thead>
          <tr>
            <th scope="col">Metric</th>
            {data.series.map(({ topic }) => (
              <th scope="col" key={topic.slug}>
                <a className="text-accent" href={topicHref(topic.slug)}>
                  {topic.label}
                </a>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {metrics.map(([name, render]) => (
            <tr key={name}>
              <th scope="row">{name}</th>
              {data.series.map((line) => (
                <td key={line.topic.slug}>{render(line)}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

type Results = Map<string, DataState<TopicData>>;
export default function CompareView({
  initial,
}: {
  initial?: { index: IndexData; topics: TopicData[] };
}) {
  const { state, retry } = useData(fetchIndex, !initial);
  const index = initial?.index ?? (state.kind === "ready" ? state.data : null);
  const [query, setQuery] = useState(() =>
    parseCompare("?topics=" + (initial?.topics.map((t) => t.slug).join(",") ?? "")),
  );
  const [results, setResults] = useState<Results>(
    () => new Map(initial?.topics.map((t) => [t.slug, { kind: "ready", data: t }])),
  );
  const [term, setTerm] = useState("");
  const { topics, range, grain, mode } = query;
  useEffect(() => {
    function sync() {
      setQuery(parseCompare(location.search));
      setTerm("");
    }
    sync();
    window.addEventListener("popstate", sync);
    return () => window.removeEventListener("popstate", sync);
  }, []);
  function record(slug: string, value: DataState<TopicData>) {
    setResults((prev) => new Map(prev).set(slug, value));
  }
  useEffect(() => {
    let active = true;
    for (const slug of topics)
      fetchTopic(slug).then((value) => {
        if (active) record(slug, value);
      });
    return () => {
      active = false;
    };
  }, [topics]);
  function update(change: Partial<Comparison>) {
    const next = { ...query, ...change };
    history.pushState(null, "", serializeCompare(next));
    setQuery(next);
    if (change.topics) setTerm("");
  }
  const data = useMemo(
    () =>
      alignComparison(
        topics.flatMap((slug) => {
          const r = results.get(slug);
          return r?.kind === "ready" ? [r.data] : [];
        }),
        range,
        grain,
        mode,
      ),
    [topics, results, range, grain, mode],
  );
  const full = topics.length >= 3;
  const candidates = index?.topics.filter((t) => !topics.includes(t.slug)) ?? [];
  const choices = (
    term.trim()
      ? search(candidates, term)
      : sortEntries(
          candidates.filter((t) => t.stats.rank_all !== null),
          "rank_all",
          "asc",
        )
  ).slice(0, 6);
  return (
    <>
      <h1>Compare topics</h1>
      {index ? (
        <UniverseBanner size={index.size} as_of={index.as_of} />
      ) : state.kind === "error" ? (
        <StatePanel kind="error" message={state.message} retry={retry} />
      ) : (
        <StatePanel kind={state.kind === "unpublished" ? "unpublished" : "loading"} />
      )}
      <section className="panel analysis" aria-label="Select topics">
        <div className="picker">
          {topics.map((slug, i) => (
            <button
              key={slug}
              className="chip"
              aria-label={"Remove " + slug}
              onClick={() => update({ topics: topics.filter((s) => s !== slug) })}
            >
              <span style={{ backgroundColor: colors[i] }} />
              {index?.topics.find((t) => t.slug === slug)?.label ?? slug} ×
            </button>
          ))}
          <input
            type="search"
            value={term}
            disabled={full || !index}
            placeholder="Search topics to add…"
            aria-label="Add topic"
            onChange={(e) => setTerm(e.target.value)}
          />
          <span className="text-muted" role="status">
            {full
              ? "3 of 3 selected · Remove a topic to add another"
              : topics.length + " of 3 selected"}
          </span>
        </div>
        {!topics.length && (
          <p className="mt-3">Choose up to three topics to compare their Wikipedia pageviews.</p>
        )}
        {index && !full && (
          <div className="picker mt-3 text-muted">
            {term.trim() ? "Matches" : "Top ranked"}
            {choices.map((t) => (
              <button
                className="btn"
                key={t.slug}
                onClick={() => update({ topics: [...topics, t.slug] })}
              >
                + {t.label}
              </button>
            ))}
            {!choices.length && " · No matching topics"}
          </div>
        )}
      </section>
      {topics.map((slug) => {
        const r = results.get(slug);
        if (r?.kind === "ready") return null;
        if (r?.kind === "error")
          return (
            <StatePanel
              key={slug}
              kind="error"
              message={slug + " · " + r.message}
              retry={() => {
                record(slug, { kind: "loading" });
                r.retry().then((value) => record(slug, value));
              }}
            />
          );
        return (
          <StatePanel
            key={slug}
            kind={r?.kind === "unpublished" ? "unpublished" : "loading"}
            message={slug}
          />
        );
      })}
      {topics.length > 0 && (
        <section className="panel analysis">
          <div className="analysis-bar">
            <ChartControls
              range={range}
              grain={grain}
              onRange={(range) => update({ range })}
              onGrain={(grain) => update({ grain })}
            />
            <div className="segments" role="group" aria-label="Mode">
              {(["absolute", "normalized"] as const).map((m) => (
                <button key={m} aria-pressed={mode === m} onClick={() => update({ mode: m })}>
                  {m === "absolute" ? "Absolute" : "Normalized (0–100)"}
                </button>
              ))}
            </div>
          </div>
          {data.series.length > 0 && <TrendChart data={data} selection={topics} />}
          <p className="text-muted text-sm">
            {mode === "normalized" &&
              "Each topic’s range peak equals 100. The table shows raw views. "}
            Gaps indicate missing observations. Period totals may be incomplete.
          </p>
        </section>
      )}
      {data.series.length > 0 && <Summary data={data} />}
    </>
  );
}
