import { buildSparklineSegments } from "../lib/sparkline";
import { changeDirection, MISSING } from "../lib/format";
export default function Sparkline({
  values,
  change,
}: {
  values: (number | null)[];
  change: number | null;
}) {
  const segments = buildSparklineSegments(values);
  const direction = changeDirection(change);
  return segments.length ? (
    <svg
      className={
        direction === "up" ? "text-up" : direction === "down" ? "text-down" : "text-accent"
      }
      viewBox="0 0 100 30"
      width="94"
      height="28"
      aria-hidden="true"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinejoin="round"
      strokeLinecap="round"
    >
      {segments.map((d) => (
        <path key={d} d={d} />
      ))}
    </svg>
  ) : (
    <span>{MISSING}</span>
  );
}
