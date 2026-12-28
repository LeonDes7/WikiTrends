import Pager from "./Pager";
import { Scout } from "./WeeklyArt";
import { useMemo, useEffect, useRef, useState } from "react";
import { align, type Selection } from "../lib/articleCompare";
import type { ArticleSeries } from "../lib/articleSeries";
import { formatDate, formatInteger } from "../lib/format";

export const articleColors = ["#38bdf8", "#fbbf24", "#c4b5fd"];
type Data = ReturnType<typeof align>;
export function ChartLoader() {
  return (
    <div role="status" className="chart-loader">
      <Scout pose="read" />
      <span>Loading pageviews…</span>
    </div>
  );
}
function Plot({ data, colors, loading }: { data: Data; colors: string[]; loading: boolean }) {
  const [mounted, setMounted] = useState<Data>();
  const node = useRef<HTMLDivElement>(null);
  const [failed, setFailed] = useState(false);
  const empty = !data.series.some((s) => s.values.some((v) => v !== null));
  useEffect(() => {
    const target = node.current;
    if (!target || empty) return;
    let cancelled = false;
    let dispose: (() => void) | undefined;
    import("./echartsRenderer")
      .then(({ mount }) => {
        if (!cancelled) {
          dispose = mount(target, data, colors, false, "arcade");
          setMounted(data);
        }
      })
      .catch(() => {
        if (!cancelled) setFailed(true);
      });
    return () => {
      cancelled = true;
      dispose?.();
    };
  }, [data, empty, colors]);
  if (empty)
    return (
      <div className="trend-chart chart-stage">
        {loading ? <ChartLoader /> : <p>No complete values to plot for this range and scale.</p>}
      </div>
    );
  if (failed) return <p>Chart unavailable. Use the data table below.</p>;
  return (
    <div className="chart-stage">
      <div className="trend-chart min-w-0" aria-hidden="true" ref={node} />
      {(loading || mounted !== data) && <ChartLoader />}
    </div>
  );
}

function Counts({ data }: { data: Data }) {
  const [page, setPage] = useState(0);
  const normalized = data.mode === "normalized";
  const size = Math.max(1, Math.floor(10 / Math.max(1, data.series.length)));
  const pages = Math.ceil(data.dates.length / size);
  const current = Math.min(page, Math.max(0, pages - 1));
  const start = current * size;
  const dates = data.dates.slice(start, start + size);
  return (
    <>
      <Pager label="Pageview counts" page={current} pages={pages} go={setPage} />
      <div className="overflow-auto" tabIndex={0} role="region" aria-label="Article data">
        <table className="w-full text-left">
          <caption>
            {normalized ? "Normalized values and views" : "Pageviews"} by period (UTC)
          </caption>
          <thead>
            <tr>
              <th scope="col">Period start</th>
              <th scope="col">Article</th>
              <th scope="col">Views</th>
              {normalized && <th scope="col">0–100</th>}
              <th scope="col">Days observed / expected</th>
              <th scope="col">Status</th>
            </tr>
          </thead>
          <tbody>
            {dates.map((date, offset) =>
              data.series.map((s) => {
                const i = start + offset;
                const point = s.byDate.get(date);
                return (
                  <tr key={date + s.topic.slug}>
                    <th scope="row" className="whitespace-nowrap">
                      {date}
                    </th>
                    <td>{s.topic.label}</td>
                    <td>{formatInteger(s.raw[i])}</td>
                    {normalized && <td>{s.values[i]?.toFixed(1) ?? "—"}</td>}
                    <td>{point ? point.observedDays + " / " + point.expectedDays : "—"}</td>
                    <td>
                      {point?.partial ? "Partial" : point?.complete ? "Complete" : "Missing"}
                    </td>
                  </tr>
                );
              }),
            )}
          </tbody>
        </table>
      </div>
    </>
  );
}

export default function ArticleChart({
  articles,
  selection,
  colors = articleColors,
  loading = false,
}: {
  articles: ArticleSeries[];
  selection: Selection;
  colors?: string[];
  loading?: boolean;
}) {
  const data = useMemo(
    () => align(articles, selection.mode, selection.range),
    [articles, selection.mode, selection.range],
  );
  const normalized = data.mode === "normalized";
  const peak = data.series.length === 1 ? data.series[0]?.summary : undefined;
  return (
    <>
      <p className="text-muted">
        {articles[0]?.start} to {articles[0]?.end} (UTC) &middot; {data.grain} user views across all
        devices
      </p>
      {normalized && (
        <p>
          Each article's peak is 100. A series without a positive peak has no normalized values.
        </p>
      )}
      <div className="plot-key">
        {data.series.map(({ topic, summary }, i) => (
          <span key={topic.slug}>
            <i aria-hidden="true" style={{ color: colors[i] }} />
            {topic.label}
            {data.series.length > 1 &&
              summary.peakDate &&
              summary.peakViews != null &&
              (!normalized || summary.peakViews > 0) && (
                <small className="series-peak" style={{ color: colors[i] }}>
                  <span aria-hidden="true">★</span>
                  <span className="sr-only">Peak</span> {formatDate(summary.peakDate)} ·{" "}
                  {formatInteger(summary.peakViews)} views
                </small>
              )}
          </span>
        ))}
        {peak?.peakDate && peak.peakViews != null && (!normalized || peak.peakViews > 0) && (
          <span className="peak-label">
            <span aria-hidden="true">★</span> Peak · {formatDate(peak.peakDate)} ·{" "}
            {formatInteger(peak.peakViews)} views
          </span>
        )}
      </div>
      <Plot data={data} colors={colors} loading={loading} />
      <p className="text-sm text-muted">
        Gaps mark missing days or partial calendar periods. Weeks start on Monday. Day counts cover
        only the requested dates.
      </p>
      <details key={JSON.stringify(data.series.map((s) => s.topic.slug))} className="min-w-0">
        <summary className="cursor-pointer text-accent">View pageview counts</summary>
        <Counts key={selection.range} data={data} />
      </details>
    </>
  );
}
