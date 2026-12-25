import { useState } from "react";
import { lookup, LookupError } from "../lib/lookup";
import { formatInteger } from "../lib/format";
import { buildSparklineSegments } from "../lib/sparkline";

type Series = Awaited<ReturnType<typeof lookup.article>>;
type Range = Parameters<typeof lookup.article>[1];
type Task = { text: string; range?: Range };
type State =
  | { kind: "idle" }
  | { kind: "busy"; task: Task }
  | { kind: "failed"; task: Task; message: string }
  | { kind: "results"; titles: string[] }
  | { kind: "ready"; series: Series; range: Range };

function WikipediaLink({ title }: { title: string }) {
  const href = "https://en.wikipedia.org/w/index.php?" + new URLSearchParams({ title });
  return (
    <a className="text-accent underline" href={href} target="_blank" rel="noopener noreferrer">
      Open on Wikipedia &nearr;
    </a>
  );
}

function Trend({ series }: { series: Series }) {
  const paths = buildSparklineSegments(series.points.map((p) => p.views));
  return (
    <>
      <p className="text-muted">
        {series.start} to {series.end} (UTC) &middot; {series.granularity} user views across all
        devices
      </p>
      {paths.length ? (
        <svg
          className="w-full max-w-2xl text-accent"
          viewBox="0 0 100 30"
          aria-hidden="true"
          fill="none"
          stroke="currentColor"
          strokeWidth=".65"
          strokeLinecap="round"
          strokeLinejoin="round"
        >
          {paths.map((d) => (
            <path key={d} d={d} />
          ))}
        </svg>
      ) : (
        <p>No complete periods were returned for this range.</p>
      )}
      <p className="text-muted text-sm">
        Gaps indicate missing days. Weeks start on Monday. Edge periods include only dates in this
        range.
      </p>
      <details>
        <summary className="cursor-pointer text-accent">View pageview counts</summary>
        <table className="w-full max-w-md">
          <thead>
            <tr>
              <th className="text-left">Period start</th>
              <th className="text-right">Views</th>
            </tr>
          </thead>
          <tbody>
            {series.points.map((p) => (
              <tr key={p.date}>
                <td>{p.date}</td>
                <td className="text-right">{formatInteger(p.views)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </>
  );
}

export default function ArticleLookup() {
  const [query, setQuery] = useState("");
  const [state, setState] = useState<State>({ kind: "idle" });
  const busy = state.kind === "busy";
  async function run(task: Task) {
    setState({ kind: "busy", task });
    try {
      if (task.range) {
        const series = await lookup.article(task.text, task.range);
        setState({ kind: "ready", series, range: task.range });
      } else setState({ kind: "results", titles: await lookup.search(task.text) });
    } catch (error) {
      const status = error instanceof LookupError ? error.status : 0;
      const message =
        status === 429 || status === 503
          ? "Wikimedia is busy. A retry will wait for the server's cooldown."
          : status === 404
            ? "No pageviews were found for this article."
            : "Check your connection and try again, or open Wikipedia directly.";
      setState({ kind: "failed", task, message });
    }
  }
  return (
    <div className="grid gap-5 max-w-3xl [overflow-wrap:anywhere]">
      <form
        className="grid gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          if (!busy && query.trim()) void run({ text: query.trim() });
        }}
      >
        <label htmlFor="article-query">Search English Wikipedia</label>
        <div className="flex gap-2">
          <input
            className="min-w-0 flex-1"
            type="search"
            required
            id="article-query"
            placeholder="Article title or keyword"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
          <button className="btn primary-action" disabled={busy || !query.trim()}>
            Search
          </button>
        </div>
        <p className="text-muted text-sm">
          Searching or opening an article shares your query or title and IP address with Wikimedia.
        </p>
      </form>
      {state.kind === "busy" && (
        <p role="status">
          {state.task.range ? "Loading pageviews" : "Searching Wikipedia"}&hellip;
        </p>
      )}
      {state.kind === "failed" && (
        <section className="panel p-5 grid gap-3">
          <div role="alert">
            <h2 className="font-semibold text-lg">Could not load {state.task.text}</h2>
            <p className="text-muted">{state.message}</p>
          </div>
          <div className="flex flex-wrap gap-4 items-center">
            <button className="btn" onClick={() => void run(state.task)}>
              Retry
            </button>
            <WikipediaLink title={state.task.text} />
          </div>
        </section>
      )}
      {state.kind === "results" &&
        (state.titles.length ? (
          <section>
            <h2 className="font-semibold mb-2">Choose an article to see pageviews</h2>
            <ul className="panel divide-y divide-border">
              {state.titles.map((title) => (
                <li key={title}>
                  <button
                    className="text-left w-full text-accent p-3 hover:bg-surface-2"
                    onClick={() => void run({ text: title, range: "30d" })}
                  >
                    {title}
                  </button>
                </li>
              ))}
            </ul>
          </section>
        ) : (
          <p role="status">No articles found. Try a different title.</p>
        ))}
      {state.kind === "ready" && (
        <section className="panel p-5 grid gap-4 min-w-0">
          <div className="flex flex-wrap justify-between items-center gap-2">
            <h2 className="text-xl font-semibold">{state.series.title}</h2>
            <WikipediaLink title={state.series.title} />
          </div>
          {state.series.redirected && (
            <p>
              Redirected from {state.series.requested}. Counts exclude redirects and former titles.
            </p>
          )}
          <div className="segments flex w-fit" role="group" aria-label="Date range">
            {(["7d", "30d", "90d", "1y", "3y"] as const).map((range) => (
              <button
                key={range}
                aria-pressed={range === state.range}
                onClick={() => void run({ text: state.series.requested, range })}
              >
                {range}
              </button>
            ))}
          </div>
          <Trend series={state.series} />
        </section>
      )}
    </div>
  );
}
