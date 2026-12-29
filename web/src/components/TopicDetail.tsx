import { useCallback, useEffect, useState } from "react";
import { fetchTopic, useData } from "../lib/data";
import type { TopicData } from "../lib/contracts";
import { categoryHref, categoryByKey } from "../lib/categories";
import { compareHref } from "../lib/compare";
import { formatInteger as count, formatDate } from "../lib/format";
import { alignComparison, type RangeKey, type GrainKey } from "../lib/series";
import TrendChart, { ChartControls } from "./TrendChart";
import ChangeBadge from "./ChangeBadge";
import UniverseBanner from "./UniverseBanner";
import StatePanel from "./StatePanel";

export default function TopicDetail({ slug, initial }: { slug: string; initial?: TopicData }) {
  const load = useCallback(() => fetchTopic(slug), [slug]);
  const { state, retry } = useData(load, !initial);
  const [range, setRange] = useState<RangeKey>("90d");
  const [grain, setGrain] = useState<GrainKey>("daily");
  const topic = initial ?? (state.kind === "ready" ? state.data : null);
  if (!topic)
    return state.kind === "error" ? (
      <StatePanel kind="error" message={state.message} retry={retry} />
    ) : (
      <StatePanel kind={state.kind === "unpublished" ? "unpublished" : "loading"} />
    );
  const s = topic.stats;
  const chart = alignComparison([topic], range, grain, "absolute");
  const summary = chart.series[0]?.summary;
  const metrics = [
    ["Latest views", count(s.latest_views)],
    ["Overall rank", count(s.rank_all)],
    ["Category rank", count(s.rank_category)],
    ["Retained daily average", count(s.avg_daily)],
    ["Retained peak", count(s.peak_views), formatDate(s.peak_date)],
    ["1D growth", <ChangeBadge value={s.pct_1d} />],
    ["7D growth", <ChangeBadge value={s.pct_7d} />],
    ["30D growth", <ChangeBadge value={s.pct_30d} />],
    ["YoY growth", <ChangeBadge value={s.pct_yoy} />],
    ["7D gain", <ChangeBadge absolute value={s.delta_7d} />],
  ] as const;
  return (
    <>
      <div className="analysis-bar">
        <div>
          <h1>{topic.label}</h1>
          <a className="pill" href={categoryHref(topic.category)}>
            {categoryByKey(topic.category)?.displayName ?? topic.category}
          </a>
        </div>
        <div className="flex gap-3 flex-wrap">
          <a className="btn" href={topic.wiki_url} target="_blank" rel="noopener noreferrer">
            Wikipedia ↗
          </a>
          <a className="btn primary-action" href={compareHref([slug])}>
            Compare topic
          </a>
        </div>
      </div>
      <UniverseBanner size={topic.size} as_of={topic.as_of} />
      <dl className="panel metrics tabular">
        {metrics.map(([name, value, note]) => (
          <div key={name}>
            <dt>{name}</dt>
            <dd>
              {value} {note && <small>{note}</small>}
            </dd>
          </div>
        ))}
      </dl>
      <section className="panel analysis">
        <div className="analysis-bar">
          <h2>Pageview history</h2>
          <ChartControls range={range} grain={grain} onRange={setRange} onGrain={setGrain} />
        </div>
        <p className="summary-strip tabular">
          Range average <strong>{count(summary?.average)}</strong> Range peak{" "}
          <strong>{count(summary?.peakViews)}</strong> {formatDate(summary?.peakDate)}
        </p>
        <TrendChart data={chart} selection={[slug]} />
      </section>
      <div className="text-muted mt-4">
        {topic.former_titles.length > 0 && (
          <p>
            Includes former titles ·{" "}
            {topic.former_titles.map((t) => t.replaceAll("_", " ")).join(", ")}
          </p>
        )}
        <p>
          Automatic redirects are excluded in v1. Gaps indicate missing data. Weekly and monthly
          totals use period start dates and can include incomplete periods.
        </p>
      </div>
    </>
  );
}

export function TopicLookup() {
  const [slug, setSlug] = useState("");
  useEffect(() => {
    setSlug(new URLSearchParams(location.search).get("slug") ?? "");
  }, []);
  return slug ? (
    <TopicDetail slug={slug} />
  ) : (
    <>
      <h1>Explore topics</h1>
      <p>
        Search above or browse the{" "}
        <a className="text-accent" href="/rankings/">
          topic rankings
        </a>{" "}
        to open a pageview history.
      </p>
    </>
  );
}
