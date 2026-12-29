import { changeDirection, formatChange, formatInteger } from "../lib/format";
export default function ChangeBadge({
  value,
  absolute = false,
}: {
  value: number | null;
  absolute?: boolean;
}) {
  const dir = changeDirection(value);
  return (
    <span
      className={
        "tabular " + (dir === "up" ? "text-up" : dir === "down" ? "text-down" : "text-muted")
      }
    >
      {absolute ? (dir === "up" ? "+" : "") + formatInteger(value) : formatChange(value)}
    </span>
  );
}
