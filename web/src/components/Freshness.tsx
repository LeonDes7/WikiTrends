import type { Week } from "../lib/weeklyData";
import { published } from "../lib/weeklyFormat";
import { weekLink } from "../lib/weeklyLinks";
export default function Freshness({ week }: { week: Week }) {
  return (
    <section className="panel p-3">
      <h2>Latest publication</h2>
      <p>
        Week of <a href={weekLink(week.week_start)}>{week.week_start}</a> · {week.status} · Revision{" "}
        {week.revision}
      </p>
      <p>
        Published <time dateTime={week.published_at}>{published(week)}</time>
      </p>
      <p>
        Run <code>{week.run_id}</code> · Git SHA <code>{week.git_sha}</code>
      </p>
    </section>
  );
}
