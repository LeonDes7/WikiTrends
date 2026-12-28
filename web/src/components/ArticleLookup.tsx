import Pager from "./Pager";
import { Player, Picture, Scout } from "./WeeklyArt";
import { ComparisonSummary, Metrics, Examples, EmptyCard } from "./ComparisonCards";
import { useMemo, useState, useEffect, useCallback, useRef } from "react";
import { lookup, LookupFailure, type SearchPage } from "../lib/lookup";
import type { FailureKind } from "../lib/lookupTransport";
import type { ArticleSeries } from "../lib/articleSeries";
import { distinct, parse, serialize, type Selection } from "../lib/articleCompare";
import { ranges, type RangeKey } from "../lib/series";
import ArticleChart, { articleColors, ChartLoader } from "./ArticleChart";
import { takePendingSearch } from "../lib/pendingSearch";

const loadingMessage = "Loading pageviews…";
const searching = "Searching Wikipedia…";
const messages: Record<FailureKind, string> = {
  excluded: "This article is unavailable under the general-audience policy.",
  not_found: "This title is missing or invalid on English Wikipedia.",
  no_views: "No pageviews were returned for this range.",
  rate_limited: "Wikimedia asked us to pause. A retry will wait for the cooldown.",
  unavailable: "Wikimedia could not serve this request. Try again later.",
  timeout: "Wikimedia took too long to respond. Retry or choose a shorter range.",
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
      Open on Wikipedia ↗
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
  if (error.kind === "excluded")
    return (
      <p className="panel p-5" role="alert">
        <Scout pose="error" />
        {messages.excluded} Try a different article.
      </p>
    );
  return (
    <section className="panel p-5 grid gap-3">
      <div role="alert">
        <Scout pose="error" />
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
type Results = SearchPage & { text: string; start?: number };
export function SearchResults({
  results,
  more,
  pending = false,
  choose,
}: {
  results: Results;
  pending?: boolean;
  more: () => void;
  choose: (title: string) => void;
}) {
  const pages = Math.max(1, Math.ceil(results.titles.length / 10));
  const [page, setPage] = useState(Math.min(pages - 1, Math.floor((results.start ?? 0) / 10)));
  return (
    <section className="grid gap-2">
      <Pager
        label="Search results"
        pending={pending}
        total={
          results.totalHits ? Math.max(pages + 1, Math.ceil(results.totalHits / 10)) : undefined
        }
        page={page}
        pages={pages}
        go={setPage}
        more={results.nextOffset !== null ? more : undefined}
      />
      {results.titles.length > 0 && (
        <ul
          id="suggestions"
          aria-label="Article suggestions"
          className="panel divide-y divide-border"
          onKeyDown={(event) => {
            const options = Array.from(event.currentTarget.querySelectorAll("button"));
            if (event.key === "Escape") document.getElementById("article-query")?.focus();
            if (event.key !== "ArrowDown" && event.key !== "ArrowUp") return;
            event.preventDefault();
            const i = options.indexOf(event.target as HTMLButtonElement);
            options[
              (i + (event.key === "ArrowDown" ? 1 : -1) + options.length) % options.length
            ]?.focus();
          }}
        >
          {results.titles.slice(page * 10, page * 10 + 10).map((title) => (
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
      {results.nextOffset === null && (
        <p role="status" className="text-muted">
          {!results.titles.length && <Scout pose="lost" />}
          {results.titles.length
            ? pages === 1
              ? "All results shown."
              : "All results loaded."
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
  const [cacheNotice, setCacheNotice] = useState("");
  useEffect(() => {
    // Drop cached articles that have passed their 24-hour lifetime each time the page opens.
    void lookup.purgeCache();
  }, []);
  const [selection, setSelection] = useState<Selection>(() =>
    parse(typeof window === "undefined" ? "" : location.search),
  );
  const [replaceTitle, setReplaceTitle] = useState<string>();
  const [slot, setSlot] = useState<number>();
  const chosenColor = useRef<string | undefined>(undefined);
  const [notice, setNotice] = useState("");
  const [comparing, setComparing] = useState(false);
  const [palette, setPalette] = useState(new Map<string, string>());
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

  const [busy, setBusy] = useState(selection.titles.length ? loadingMessage : "");
  const loading = busy === loadingMessage;
  // Keep one coherent range on screen until the entire replacement is ready.
  const displayed = useRef<Selection>(selection);
  const [displayRange, setDisplayRange] = useState(selection.range);
  const generation = useRef(0);
  const open = useCallback(async function load(
    next: Selection,
    push = true,
    retry?: string,
    previous?: typeof outcomes,
  ) {
    const id = ++generation.current;
    if (push) {
      const params = new URLSearchParams(next.titles.length ? serialize(next) : "");
      if (new URLSearchParams(location.search).has("compare")) params.set("compare", "1");
      history.pushState(null, "", location.pathname + (params.size ? "?" + params : ""));
      window.dispatchEvent(new Event("article-selection"));
      setNotice("");
    }
    const preferred = chosenColor.current;
    chosenColor.current = undefined;
    setSlot(undefined);
    setPalette((previous) => {
      const assigned = new Map([...previous].filter(([title]) => next.titles.includes(title)));
      for (const title of next.titles) {
        const color =
          preferred && ![...assigned.values()].includes(preferred)
            ? preferred
            : articleColors.find((c) => ![...assigned.values()].includes(c));
        if (!assigned.has(title) && color) assigned.set(title, color);
      }
      return assigned.size === previous.size &&
        [...assigned].every(([key, value]) => previous.get(key) === value)
        ? previous
        : assigned;
    });
    setReplaceTitle(undefined);
    setSelection(next);
    setProblem(undefined);
    setResults(undefined);
    setQuery("");
    const current = displayed.current;
    const sameTitles =
      next.titles.length === current.titles.length &&
      next.titles.every((title, i) => title === current.titles[i]);
    if (!sameTitles) {
      setOutcomes(
        (old) =>
          new Map(
            [...old].filter(
              ([title]) => current.range === next.range && next.titles.includes(title),
            ),
          ),
      );
      displayed.current = next;
      setDisplayRange(next.range);
    }
    setBusy(next.titles.length ? loadingMessage : "");
    const results = await loadComparison(
      next.titles,
      async (title) => {
        if (id !== generation.current) throw Error("Superseded");
        return lookup.article(title, next.range);
      },
      previous,
      retry,
      (partial) => {
        if (id === generation.current && next.range === current.range)
          setOutcomes((old) => new Map([...old, ...partial]));
      },
    );
    if (id !== generation.current) return;
    displayed.current = next;
    setDisplayRange(next.range);
    setOutcomes(results);
    setBusy("");
  }, []);
  useEffect(() => {
    const navigate = () => {
      const params = new URLSearchParams(location.search);
      const next = parse(location.search);
      setComparing(params.has("compare"));
      const raw = params.getAll("titles").flatMap((t) => t.split("|"));
      const invalid =
        raw.length > 3 ||
        raw.some((t) => !t.trim() || t.length > 255) ||
        (["range", "mode"] as const).some((k) => params.has(k) && params.get(k) !== next[k]);
      setNotice(
        invalid
          ? "Some link settings were invalid. Showing up to three valid titles with supported settings."
          : "",
      );
      next.titles = next.titles.filter((t) => t.length <= 255);
      void open(next, false);
    };
    navigate();
    window.addEventListener("popstate", navigate);
    return () => {
      generation.current++;
      window.removeEventListener("popstate", navigate);
    };
  }, [open]);
  useEffect(() => {
    // A search started from the site header arrives here once, without a query in the URL.
    if (location.hash === "#search-again") {
      setNotice(
        "Your browser blocked session storage, so your search was not carried over. Enter it again.",
      );
      requestAnimationFrame(() => document.getElementById("article-query")?.focus());
      return;
    }
    const text = takePendingSearch();
    if (text && !parse(location.search).titles.length) {
      setQuery(text);
      void search(text);
    }
  }, []);

  async function search(text: string, previous?: Results) {
    const id = ++generation.current;
    setProblem(undefined);
    setBusy(searching);
    if (!previous) setResults(undefined);
    try {
      const result = await lookup.search(text, previous?.nextOffset ?? 0);
      if (id === generation.current)
        setResults({
          ...result,
          start: previous?.titles.length ?? 0,
          text,
          titles: distinct([...(previous?.titles ?? []), ...result.titles]),
        });
    } catch (e) {
      if (id === generation.current) {
        if (failure(e).kind === "excluded") setQuery("");
        setProblem({ title: text, error: failure(e), retry: () => void search(text, previous) });
      }
    } finally {
      if (id === generation.current) setBusy("");
    }
  }
  function change(next: Selection) {
    if (next.mode !== selection.mode) {
      history.replaceState(null, "", "?" + serialize(next) + (comparing ? "&compare=1" : ""));
      setSelection(next);
    } else if (next.range !== selection.range) void open(next);
  }
  const colors = useMemo(
    () => articles.map((a) => palette.get(a.requested) ?? "#38bdf8"),
    [articles, palette],
  );
  const selected = selection.titles.filter((title) => {
    const item = outcomes.get(title);
    return item?.status !== "fulfilled" || articles.includes(item.value);
  });
  const compareView = comparing || selection.titles.length > 1;
  const single = !compareView && (articles.length === 1 || (loading && selected.length === 1));
  const showSearch = (!compareView && !single) || slot !== undefined || !!replaceTitle;
  function edit(i: number, title?: string) {
    setSlot(i);
    setReplaceTitle(title);
    setQuery("");
    setResults(undefined);
    setProblem(undefined);
    requestAnimationFrame(() => document.getElementById("article-query")?.focus());
  }
  const longer: RangeKey | undefined = ranges[ranges.indexOf(selection.range) + 1];
  return (
    <div className="arcade-lookup grid min-w-0 gap-3 [overflow-wrap:anywhere]">
      <div className="article-head">
        <h1>
          <Picture kind={compareView ? "stars" : single ? "rocket" : "library"} />
          {compareView ? "Compare articles" : single ? "Article trends" : "Find an article"}
        </h1>
        {single && (
          <button
            type="button"
            className="btn primary-action"
            disabled={loading}
            onClick={() => {
              const params = new URLSearchParams(serialize(selection));
              params.set("compare", "1");
              history.pushState(null, "", "?" + params);
              setComparing(true);
              window.dispatchEvent(new Event("article-selection"));
              edit(articleColors.findIndex((c) => !colors.includes(c)));
            }}
          >
            ＋ Compare
          </button>
        )}
      </div>
      {notice && (
        <p role="status">
          {notice}{" "}
          <a className="text-accent" href="/article/">
            Reset lookup
          </a>
        </p>
      )}
      {compareView && (
        <p className="text-muted">
          Choose two or three articles to compare their pageviews on one chart.
        </p>
      )}
      {(single || compareView) && (
        <div className={compareView ? "compare-grid" : "single-card"}>
          {(compareView ? articleColors : colors.length ? colors : articleColors.slice(0, 1)).map(
            (color, i) => {
              const a = articles[colors.indexOf(color)];
              if (
                !a &&
                loading &&
                (single || selected.some((t) => palette.get(t) === color && !outcomes.has(t)))
              )
                return (
                  <section
                    key={color}
                    className="metric-card pending-card"
                    aria-label="Loading article"
                    aria-busy="true"
                    style={{ borderTopColor: color }}
                  >
                    <div className="card-head">
                      {compareView && <Player slot={i} />}
                      <span>Loading article…</span>
                    </div>
                    <div aria-hidden="true" className="pending-stats">
                      <span />
                      <span />
                      <span />
                    </div>
                  </section>
                );
              if (!a)
                return (
                  <EmptyCard
                    key={color}
                    slot={i}
                    active={slot === i}
                    disabled={!!busy || selected.length >= 3}
                    choose={() => edit(i)}
                  />
                );
              return (
                <section className="metric-card" key={color} style={{ borderTopColor: color }}>
                  <div className="card-head">
                    {compareView && <Player slot={i} />}
                    <h2 style={{ color }}>{a.title}</h2>
                    <button
                      className="text-accent"
                      disabled={!!busy}
                      aria-label={"Replace " + a.title}
                      onClick={() => edit(articleColors.indexOf(color), a.requested)}
                    >
                      Replace
                    </button>
                    <button
                      className="remove-title"
                      disabled={!!busy}
                      aria-label={"Remove " + a.title}
                      onClick={() =>
                        void open({
                          ...selection,
                          titles: selected.filter((t) => t !== a.requested),
                        })
                      }
                    >
                      ×
                    </button>
                  </div>
                  {compareView &&
                    articles.length > 1 &&
                    colors.some((c) => articleColors.indexOf(c) < i) && (
                      <span className="pixel-versus" aria-hidden="true">
                        <svg viewBox="0 0 33 23" width="46" height="34" shapeRendering="crispEdges">
                          <path
                            fill="#190c27"
                            stroke="#ffd873"
                            d="M1 4h10V2h11v2h10v15H21v2H11v-2H1z"
                          />
                          <path
                            fill="#ffe077"
                            d="M4 7h3v6h2v2h1v-2h2V7h3v7h-2v2h-2v1H8v-1H6v-2H4zm15 0h9v2h-8v2h7v1h2v4h-2v1H17v-2h9v-2h-7v-1h-2V8h2z"
                          />
                        </svg>
                      </span>
                    )}
                  <WikipediaLink title={a.title} />
                  <Metrics article={a} illustrated={single} peers={articles} color={color} />
                  {a.redirected && (
                    <small>
                      Redirected from {a.requested}. Counts exclude redirects and former titles.
                    </small>
                  )}
                </section>
              );
            },
          )}
        </div>
      )}
      {showSearch && (
        <form
          className="grid gap-3 max-w-3xl"
          onSubmit={(e) => {
            e.preventDefault();
            if (!busy && query.trim()) void search(query.trim());
          }}
        >
          {slot !== undefined && (
            <p>
              {replaceTitle ? "Replacing " + replaceTitle : "Article " + (slot + 1)}{" "}
              <button
                type="button"
                className="btn"
                onClick={() => {
                  setSlot(undefined);
                  setReplaceTitle(undefined);
                  setResults(undefined);
                  setProblem(undefined);
                  setQuery("");
                  if (busy === searching) {
                    generation.current++;
                    setBusy("");
                  }
                }}
              >
                Cancel
              </button>
            </p>
          )}
          <label htmlFor="article-query">
            {!replaceTitle && articles.length > 0 && articles.length < 3
              ? "Search English Wikipedia to compare another article"
              : "Search English Wikipedia"}
          </label>
          <div className="flex gap-2">
            <input
              className="min-w-0 flex-1"
              type="search"
              required
              id="article-query"
              autoComplete="off"
              placeholder="Article title or keyword"
              value={query}
              maxLength={255}
              onKeyDown={(e) => {
                if (e.key === "ArrowDown" && results) {
                  e.preventDefault();
                  document.querySelector<HTMLButtonElement>("#suggestions button")?.focus();
                }
                if (e.key === "Escape") setResults(undefined);
              }}
              onChange={(e) => {
                if (busy === searching) {
                  generation.current++;
                  setBusy("");
                }
                setQuery(e.target.value);
                setResults(undefined);
              }}
            />
            <button className="btn primary-action" disabled={!!busy || !query.trim()}>
              Search
            </button>
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <button
              type="button"
              className="btn"
              onClick={() => {
                setCacheNotice("Clearing...");
                void lookup
                  .clearCache()
                  .then((cleared) =>
                    setCacheNotice(
                      cleared
                        ? "Cached article data cleared."
                        : "Could not clear the stored copy. Close other WikiTrends tabs and try again. If it still fails, clear this site's data in your browser settings.",
                    ),
                  );
              }}
            >
              Clear cached article data
            </button>
            <span role="status" className="text-muted text-sm">
              {cacheNotice}
            </span>
          </div>
        </form>
      )}
      {compareView && !selected.length && !showSearch && <Examples />}
      <p role="status" className="lookup-progress">
        {busy === searching && <Scout pose="search" />}
        {loading ? "" : busy}
      </p>
      {errors.map(({ title, error }) => (
        <div key={title}>
          <FailurePanel
            busy={!!busy}
            title={title}
            error={error}
            retry={() => {
              if (!busy) void open(selection, false, title, outcomes);
            }}
            longer={longer ? () => void open({ ...selection, range: longer }) : undefined}
          />
          {selected.length > 1 && (
            <button
              className="btn"
              onClick={() =>
                void open({ ...selection, titles: selected.filter((t) => t !== title) })
              }
            >
              {error.kind === "excluded" ? "Remove unavailable article" : "Remove " + title}
            </button>
          )}
        </div>
      ))}
      {problem && (
        <FailurePanel
          {...problem}
          longer={longer ? () => void open({ ...selection, range: longer }) : undefined}
        />
      )}
      {results && (
        <>
          {replaceTitle && <p>Choose a replacement article.</p>}
          {!replaceTitle && selected.length === 3 && (
            <p>Choose a title to start a new comparison.</p>
          )}
          {!replaceTitle && !selected.length && <p>Choose an article to see pageviews.</p>}
          <SearchResults
            key={results.start}
            pending={busy === searching}
            results={results}
            more={() => void search(results.text, results)}
            choose={(title) => {
              chosenColor.current = slot === undefined ? undefined : articleColors[slot];
              void open({
                ...selection,
                titles: replaceTitle
                  ? distinct(selected.map((t) => (t === replaceTitle ? title : t)))
                  : distinct([...(selected.length === 3 ? [] : selected), title]),
              });
            }}
          />
        </>
      )}
      {(articles.length > 0 || loading) && (
        <section className="chart-panel panel min-w-0 p-4 grid gap-4">
          {articles.length > 1 && (
            <p className="text-muted text-sm">
              Bars compare each statistic across articles. Trophies mark the highest values,
              including ties. Only complete periods count.
            </p>
          )}
          <Controls selection={selection} change={change} />
          {articles.length ? (
            <ArticleChart
              loading={loading}
              colors={colors}
              articles={articles}
              selection={{ ...selection, range: displayRange }}
            />
          ) : (
            <div className="trend-chart chart-stage">
              <ChartLoader />
            </div>
          )}
          {articles.length > 1 && <ComparisonSummary articles={articles} />}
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
      <div className="grid gap-1 text-muted text-sm">
        Wikimedia receives your search text or article title and IP address.
        <details className="min-w-0">
          <summary className="text-accent cursor-pointer">Privacy &amp; data usage</summary>
          <p>
            Requests go directly from your browser to Wikimedia. WikiTrends does not keep search
            text in the address bar or browser storage once a search starts. Your browser may keep
            autofill or search history. Selected titles appear in the address bar and browser
            history so you can share them. Opened article data may be cached in this browser for up
            to 24 hours. Use Clear cached article data in the search form to remove it.{" "}
            <a className="text-accent underline" href="/about/#privacy">
              Learn more
            </a>
          </p>
        </details>
      </div>
    </div>
  );
}
