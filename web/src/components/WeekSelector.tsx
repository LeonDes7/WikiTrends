import { selectWeek } from "../lib/weeklySelect";
import type { Entry } from "../lib/weeklyData";
import { weekLink } from "../lib/weeklyLinks";
const date = new Intl.DateTimeFormat("en-US", {
  month: "short",
  day: "2-digit",
  year: "numeric",
  timeZone: "UTC",
});
export default function WeekSelector({
  entries,
  current,
  withheld = [],
}: {
  entries: Entry[];
  current: string;
  withheld?: string[];
}) {
  const { weeks, previous, next } = selectWeek(entries, current);
  const statuses = new Map(entries.map((e) => [e.week_start, e.status]));
  const dates = [...weeks, ...withheld].sort().reverse();
  const years = [...new Set(dates.map((d) => d.slice(0, 4)))];
  return (
    <nav aria-label="Weekly archive" className="week-nav">
      {previous && (
        <a className="btn" href={weekLink(previous)} aria-label="Previous week">
          ← Previous
        </a>
      )}
      <select
        aria-label="Published week"
        value={current}
        onChange={(e) => location.assign(weekLink(e.target.value))}
      >
        {years.map((year) => (
          <optgroup key={year} label={year}>
            {dates
              .filter((d) => d.startsWith(year))
              .map((d) => {
                const status = statuses.get(d);
                return (
                  <option key={d} value={d} disabled={!status}>
                    {date.format(new Date(d))}
                    {status === "complete" ? "" : " · " + (status ?? "withheld")}
                  </option>
                );
              })}
          </optgroup>
        ))}
      </select>
      {next && (
        <a className="btn" aria-label="Next week" href={weekLink(next)}>
          Next →
        </a>
      )}
      <a className="btn" href="/weekly/">
        Latest week
      </a>
    </nav>
  );
}
