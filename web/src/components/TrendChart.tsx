import { useRef, useEffect, useState } from "react";
import { grains, ranges, type ChartData, type GrainKey, type RangeKey } from "../lib/series";
import { formatDate } from "../lib/format";
export const colors = ["#38bdf8", "#fbbf24", "#c4b5fd"];
export function ChartControls({
  range,
  grain,
  onRange,
  onGrain,
}: {
  range: RangeKey;
  grain: GrainKey;
  onRange: (v: RangeKey) => void;
  onGrain: (v: GrainKey) => void;
}) {
  return (
    <>
      <div role="group" aria-label="Range" className="segments">
        {ranges.map((r) => (
          <button key={r} aria-pressed={range === r} onClick={() => onRange(r)}>
            {r.toUpperCase()}
          </button>
        ))}
      </div>
      <div role="group" aria-label="Grain" className="segments">
        {grains.map((g) => (
          <button key={g} aria-pressed={grain === g} onClick={() => onGrain(g)}>
            {g.charAt(0).toUpperCase() + g.slice(1)}
          </button>
        ))}
      </div>
    </>
  );
}
export default function TrendChart({ data, selection }: { data: ChartData; selection: string[] }) {
  const ref = useRef<HTMLDivElement>(null);
  const [error, setError] = useState(false);
  const empty = !data.series.some((s) => s.values.some((v) => v !== null));
  useEffect(() => {
    const node = ref.current;
    if (!node || empty) return;
    let cancelled = false;
    let dispose: (() => void) | undefined;
    import("./echartsRenderer")
      .then(({ mount }) => {
        if (!cancelled)
          dispose = mount(
            node,
            data,
            data.series.map((s) => colors[selection.indexOf(s.topic.slug)] ?? "#38bdf8"),
          );
      })
      .catch(() => {
        if (!cancelled) setError(true);
      });
    return () => {
      cancelled = true;
      dispose?.();
    };
  }, [data, selection, empty]);
  if (empty)
    return (
      <p role="status" className="p-8 text-center text-muted">
        {data.mode === "normalized"
          ? "No positive peak to normalize in this range."
          : "No observations in this range."}
      </p>
    );
  if (error) return <p role="alert">Chart unavailable. Reload to retry.</p>;
  return (
    <div
      ref={ref}
      role="img"
      className="trend-chart"
      aria-label={
        data.grain +
        " " +
        data.mode +
        " pageviews for " +
        data.series.map((s) => s.topic.label).join(", ") +
        ", " +
        formatDate(data.dates[0]) +
        " to " +
        formatDate(data.dates.at(-1)) +
        ". Gaps indicate missing observations."
      }
    />
  );
}
