import { selectWeek } from "../lib/weeklySelect";
import type { Entry } from "../lib/weeklyData";
import { weekLink } from "../lib/weeklyLinks";
export default function WeekSelector({ entries, current }: { entries: Entry[]; current: string }) {
  const { weeks, previous, next } = selectWeek(entries, current);
  return (
    <nav aria-label="Weekly archive" className="week-nav">
      {previous && <a href={weekLink(previous)}>← Previous week</a>}
      <details>
        <summary>All published weeks ({weeks.length})</summary>
        <ul>
          {weeks.map((date) => (
            <li key={date}>
              <a aria-current={date === current ? "date" : undefined} href={weekLink(date)}>
                {date}
              </a>
            </li>
          ))}
        </ul>
      </details>
      {next && <a href={weekLink(next)}>Next week →</a>}
    </nav>
  );
}
