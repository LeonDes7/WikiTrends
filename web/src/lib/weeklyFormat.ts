import type { Leader, Week } from "./weeklyData";
const movements = {
  new: "New",
  returning: "Returning",
  rising: "↑ Rising",
  falling: "↓ Falling",
  steady: "Steady",
  unknown: "Unknown",
};
export function movement(row: Leader) {
  const delta = row.rank_delta;
  return (
    movements[row.movement] +
    (delta && ["rising", "falling"].includes(row.movement) ? " " + Math.abs(delta) : "")
  );
}
export const number = new Intl.NumberFormat("en-US");
export const coverage = (week: Week) => week.observed_dates.length + " of 7 days observed";
export const published = (week: Week) =>
  new Date(week.published_at).toISOString().slice(0, 16).replace("T", " ") + " UTC";
