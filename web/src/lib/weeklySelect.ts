import type { Entry } from "./weeklyData";
export function selectWeek(entries: Entry[], current: string) {
  const weeks = entries
    .map((e) => e.week_start)
    .sort()
    .reverse();
  const i = weeks.indexOf(current);
  if (i < 0) throw Error("Unknown week");
  return { weeks, previous: weeks[i + 1], next: weeks[i - 1] };
}
