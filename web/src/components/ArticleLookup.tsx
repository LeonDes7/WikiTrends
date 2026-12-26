import { useMemo, useState, useEffect, useCallback, useRef } from "react";
import { lookup, LookupFailure, type SearchPage } from "../lib/lookup";
import type { FailureKind } from "../lib/lookupTransport";
import type { ArticleSeries } from "../lib/articleSeries";
import { distinct, parse, serialize, type Selection } from "../lib/articleCompare";
import { ranges, type RangeKey } from "../lib/series";
import ArticleChart from "./ArticleChart";

const messages: Record<FailureKind, string> = {
  not_found: "This title is missing or invalid on English Wikipedia.",
  no_views: "No pageviews were returned for this range.",
  rate_limited: "Wikimedia asked us to pause. A retry will wait for the cooldown.",
  unavailable: "Wikimedia could not serve this request. Try again later.",
  network: "Check your connection and try again, or open Wikipedia directly.",
  invalid: "The response contained invalid data.",
  too_large: "The response exceeded the size limit.",
};
function WikipediaLink({ title }: { title: string }) {
  return (
    <a
      className="text-accent underline"
      href={"https://en.wikipedia.org/w/index.php?" + new URLSearchParams({ title })}
      target="_blank"
      rel="noopener noreferrer"
    >
      Open on Wikipedia &nearr;
    </a>
  );
}

export function FailurePanel({
  error,
  title,
  retry,
  longer,
  busy = false,
}: {
  busy?: boolean;
  error: LookupFailure;
  title: string;
  retry: () => void;
  longer?: (() => void) | undefined;
}) {
  return (
    <section className="panel p-5 grid gap-3">
      <div role="alert">
        <h2 className="font-semibold text-lg">Could not load {title}</h2>
        <p className="text-muted">{messages[error.kind]}</p>
      </div>
      <div className="flex flex-wrap gap-4 items-center">
        {error.retryable && (
          <button className="btn" disabled={busy} onClick={retry}>
            Retry
          </button>
        )}
        {error.kind === "no_views" && longer && (
          <button className="btn" onClick={longer}>
            Try a longer range
          </button>
        )}
        <WikipediaLink title={title} />
      </div>
    </section>
  );
}
type Results = SearchPage & { text: string };
export function SearchResults({
  results,
  more,
  choose,
}: {
  results: Results;
  more: () => void;
  choose: (title: string) => void;
}) {
  return (
    <section className="grid gap-2">
      {results.titles.length > 0 && (
        <ul className="panel divide-y divide-border">
          {results.titles.map((title) => (
            <li key={title}>
              <button
                className="text-left w-full text-accent p-3 hover:bg-surface-2"
                onClick={() => choose(title)}
              >
                {title}
              </button>
            </li>
          ))}
        </ul>
      )}
      {results.nextOffset !== null ? (
        <button className="btn justify-self-start" onClick={more}>
          Load more
        </button>
      ) : (
        <p role="status" className="text-muted">
          {results.titles.length
            ? "All results shown."
            : "No articles found. Try a different title."}
        </p>
      )}
    </section>
  );
}

export function Controls({
  selection,
  change,
}: {
  selection: Selection;
  change: (selection: Selection) => void;
}) {
  return (
    <div className="flex flex-wrap justify-between gap-2">
      <div className="segments flex" role="group" aria-label="Date range">
        {ranges.map((range) => (
          <button
            key={range}
            aria-pressed={range === selection.range}
            onClick={() => change({ ...selection, range })}
          >
            {range}
          </button>
        ))}
      </div>
      <div className="segments flex" role="group" aria-label="Scale">
        {(["absolute", "normalized"] as const).map((mode) => (
          <button
            key={mode}
            aria-pressed={mode === selection.mode}
            onClick={() => change({ ...selection, mode })}
          >
            {mode === "absolute" ? "Absolute" : "Normalized"}
          </button>
        ))}
      </div>
    </div>
  );
}

type Failure = { error: LookupFailure; title: string; retry: () => void };
function failure(e: unknown) {
  return e instanceof LookupFailure ? e : new LookupFailure("invalid");
}

export async function loadComparison<T>(
  titles: string[],
  request: (title: string) => Promise<T>,
  previous: Map<string, PromiseSettledResult<T>> = new Map(),
  retry?: string,
  progress?: (partial: Map<string, PromiseSettledResult<T>>) => void,
) {
  const results = new Map(previous);
  for (const title of titles) {
    if (retry && title !== retry) continue;
    try {
      results.set(title, { status: "fulfilled", value: await request(title) });
    } catch (reason) {
      results.set(title, { status: "rejected", reason });
    }
    if (title !== titles.at(-1) && !retry) progress?.(new Map(results));
  }
  return results;
}

export default function ArticleLookup() {
  const [selection, setSelection] = useState<Selection>(() =>
    parse(typeof window === "undefined" ? "" : location.search),
  );
  const [outcomes, setOutcomes] = useState(new Map<string, PromiseSettledResult<ArticleSeries>>());
  const { articles, errors } = useMemo(() => {
    const articles: ArticleSeries[] = [];
    const errors = [];
    for (const [title, result] of outcomes) {
      if (result.status === "rejected") errors.push({ title, error: failure(result.reason) });
      else if (!articles.some((a) => a.title === result.value.title)) articles.push(result.value);
    }
    return { articles, errors };
  }, [outcomes]);
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<Results>();
  const [problem, setProblem] = useState<Failure>();
  const [busy, setBusy] = useState("");
  const generation = useRef(0);
  const open = useCallback(async function load(
    next: Selection,
    push = true,
    retry?: string,
    previous?: typeof outcomes,
  ) {
    const id = ++generation.current;
    if (push)
      history.pushState(null, "", next.titles.length ? "?" + serialize(next) : location.pathname);
    setSelection(next);
    setProblem(undefined);
    setResults(undefined);
    setQuery("");
    if (!retry) setOutcomes(new Map());
    setBusy(next.titles.length ? "Loading pageviews…" : "");
    const results = await loadComparison(
      next.titles,
      async (title) => {
        if (id !== generation.current) throw Error("Superseded");
        return lookup.article(title, next.range);
      },
      previous,
      retry,
      (partial) => {
        if (id === generation.current) setOutcomes(partial);
      },
    );
    if (id !== generation.current) return;
    setOutcomes(results);
    setBusy("");
  }, []);
  useEffect(() => {
    const navigate = () => void open(parse(location.search), false);
    navigate();
    window.addEventListener("popstate", navigate);
    return () => {
      generation.current++;
      window.removeEventListener("popstate", navigate);
    };
  }, [open]);

  async function search(text: string, previous?: Results) {
    const id = ++generation.current;
    setProblem(undefined);
    setBusy("Searching Wikipedia…");
    setResults(undefined);
    try {
      const result = await lookup.search(text, previous?.nextOffset ?? 0);
      if (id === generation.current)
        setResults({
          ...result,
          text,
          titles: distinct([...(previous?.titles ?? []), ...result.titles]),
        });
    } catch (e) {
      if (id === generation.current)
        setProblem({ title: text, error: failure(e), retry: () => void search(text, previous) });
    } finally {
      if (id === generation.current) setBusy("");
    }
  }
  function change(next: Selection) {
    if (next.mode !== selection.mode) {
      history.replaceState(null, "", "?" + serialize(next));
      setSelection(next);
    } else void open(next);
  }
  const selected = articles.map((a) => a.requested);
  const longer: RangeKey | undefined = ranges[ranges.indexOf(selection.range) + 1];
  return (
    <div className="grid min-w-0 gap-5 [overflow-wrap:anywhere]">
      <form
        className="grid gap-3 max-w-3xl"
        onSubmit={(e) => {
          e.preventDefault();
          if (!busy && query.trim()) void search(query.trim());
        }}
      >
        <label htmlFor="article-query">
          {articles.length > 0 && articles.length < 3
            ? "Search English Wikipedia to compare another article"
            : "Search English Wikipedia"}
        </label>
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
          <button className="btn primary-action" disabled={!!busy || !query.trim()}>
            Search
          </button>
        </div>
        <p className="text-muted text-sm">
          Searching or opening an article shares your query or title and IP address with Wikimedia.
          Compare up to three articles. Copy the page URL to share your selection.
        </p>
      </form>
      {busy && <p role="status">{busy}</p>}
      {errors.map(({ title, error }) => (
        <FailurePanel
          key={title}
          busy={!!busy}
          title={title}
          error={error}
          retry={() => {
            if (!busy) void open(selection, false, title, outcomes);
          }}
          longer={longer ? () => void open({ ...selection, range: longer }) : undefined}
        />
      ))}
      {problem && (
        <FailurePanel
          {...problem}
          longer={longer ? () => void open({ ...selection, range: longer }) : undefined}
        />
      )}
      {results && (
        <>
          <p>
            {selected.length === 3
              ? "Choose a title to start a new comparison."
              : selected.length
                ? "Choose an article to add to the chart."
                : "Choose an article to see pageviews."}
          </p>
          <SearchResults
            results={results}
            more={() => void search(results.text, results)}
            choose={(title) =>
              void open({
                ...selection,
                titles: distinct([...(selected.length === 3 ? [] : selected), title]),
              })
            }
          />
        </>
      )}
      {articles.length > 0 && (
        <section className="panel min-w-0 p-4 grid gap-4">
          {articles.map((a) => (
            <div key={a.title}>
              <div className="flex flex-wrap items-center gap-3">
                <h2 className="text-xl font-semibold mr-auto">{a.title}</h2>
                <WikipediaLink title={a.title} />
                <button
                  className="btn"
                  disabled={!!busy}
                  aria-label={"Remove " + a.title}
                  onClick={() =>
                    void open({ ...selection, titles: selected.filter((t) => t !== a.requested) })
                  }
                >
                  Remove
                </button>
              </div>
              {a.redirected && (
                <p>Redirected from {a.requested}. Counts exclude redirects and former titles.</p>
              )}
            </div>
          ))}
          <Controls selection={selection} change={change} />
          <ArticleChart articles={articles} selection={selection} />
        </section>
      )}
      {errors.length > 0 && !articles.length && selection.titles.length > 0 && (
        <button
          className="btn justify-self-start"
          onClick={() => void open({ ...selection, titles: [] })}
        >
          Clear selection
        </button>
      )}
    </div>
  );
}
