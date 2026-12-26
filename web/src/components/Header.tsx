import { useEffect, useRef, useState } from "react";
import { fetchIndex, useData } from "../lib/data";
import { search } from "../lib/rankings";
import { categoryByKey, topicHref } from "../lib/categories";
export default function Header({ path }: { path: string }) {
  const [menu, setMenu] = useState(false);
  const [requested, request] = useState(false);
  const [open, show] = useState(false);
  const [q, setQ] = useState("");
  const [active, select] = useState(-1);
  const input = useRef<HTMLInputElement>(null);
  const { state, retry } = useData(fetchIndex, requested);
  const results =
    state.kind === "ready" && q.trim() ? search(state.data.topics, q).slice(0, 8) : [];
  const current = results[active];
  function start() {
    request(true);
    show(true);
    setMenu(false);
  }
  useEffect(() => {
    function shortcut(e: KeyboardEvent) {
      if (
        e.key !== "/" ||
        e.ctrlKey ||
        e.altKey ||
        e.metaKey ||
        (e.target instanceof HTMLElement &&
          e.target.closest("input,textarea,select,[contenteditable]"))
      )
        return;
      e.preventDefault();
      input.current?.focus();
    }
    document.addEventListener("keydown", shortcut);
    return () => document.removeEventListener("keydown", shortcut);
  }, []);
  useEffect(() => {
    if (open && current)
      document.getElementById("result-" + current.slug)?.scrollIntoView({ block: "nearest" });
  }, [current, open]);
  return (
    <header className="mast">
      <div className="wrap bar">
        <a className="brand" href="/">
          <svg aria-hidden="true" viewBox="0 0 32 32" width="30" height="30">
            <path fill="currentColor" d="M1 7h6l5 16H6zm10 0h6l5 16h-6z" />
            <path d="M21 17 27 5m-6 1 7-2 2 7" stroke="currentColor" strokeWidth="3" fill="none" />
          </svg>
          Wiki<span>Trends</span>
        </a>
        <button
          className="toggle"
          aria-label="Toggle navigation"
          aria-expanded={menu}
          aria-controls="nav"
          onClick={() => setMenu(!menu)}
        >
          <svg width="22" height="22" viewBox="0 0 24 24" aria-hidden="true">
            <path d="M2 5h20M2 12h20M2 19h20" stroke="currentColor" strokeWidth="2" />
          </svg>
        </button>
        <nav
          id="nav"
          aria-label="Main"
          className={
            import.meta.env.PUBLIC_WEEKLY_ENABLED && menu ? "shown flex-wrap" : menu ? "shown" : ""
          }
        >
          {(import.meta.env.PUBLIC_WEEKLY_ENABLED
            ? ["Home", "Rankings", "Categories", "Compare", "Weekly", "Article"]
            : ["Home", "Rankings", "Categories", "Compare"]
          ).map((label) => {
            const href = label === "Home" ? "/" : "/" + label.toLowerCase() + "/";
            return (
              <a
                key={href}
                href={href}
                aria-current={
                  (href === "/" ? path === href : path.startsWith(href)) ? "page" : undefined
                }
              >
                {import.meta.env.PUBLIC_WEEKLY_ENABLED && label === "Article"
                  ? "Article lookup"
                  : label}
              </a>
            );
          })}
        </nav>
        <div
          className="finder"
          onBlur={(e) => {
            if (!e.currentTarget.contains(e.relatedTarget)) show(false);
          }}
        >
          <svg
            width="18"
            height="18"
            viewBox="0 0 24 24"
            aria-hidden="true"
            stroke="currentColor"
            strokeWidth="2"
            fill="none"
          >
            <circle cx="10" cy="10" r="7" />
            <path d="m15 15 6 6" />
          </svg>
          <input
            role="combobox"
            aria-label="Search topics"
            placeholder="Search topics…"
            autoComplete="off"
            ref={input}
            value={q}
            aria-controls="results"
            aria-expanded={open}
            aria-autocomplete="list"
            aria-activedescendant={open && current ? "result-" + current.slug : undefined}
            onFocus={start}
            onClick={start}
            onChange={(e) => {
              setQ(e.target.value);
              select(-1);
              start();
            }}
            onKeyDown={(e) => {
              if (e.key === "Escape") {
                show(false);
                select(-1);
              }
              if (e.key === "ArrowDown" || e.key === "ArrowUp") {
                e.preventDefault();
                start();
                if (results.length)
                  select(
                    e.key === "ArrowDown"
                      ? (active + 1) % results.length
                      : active <= 0
                        ? results.length - 1
                        : active - 1,
                  );
              }
              if (e.key === "Enter" && open) {
                const hit = current ?? results[0];
                if (hit) window.location.assign(topicHref(hit.slug));
              }
            }}
          />
          <kbd>/</kbd>
          <div className="popup" hidden={!open}>
            <ul id="results" role="listbox" aria-label="Matching topics">
              {results.map((t, i) => (
                <li
                  role="option"
                  id={"result-" + t.slug}
                  key={t.slug}
                  aria-selected={i === active}
                  onMouseDown={(e) => e.preventDefault()}
                  onClick={() => window.location.assign(topicHref(t.slug))}
                >
                  {t.label}
                  <small>{categoryByKey(t.category)?.displayName}</small>
                </li>
              ))}
            </ul>
            {!results.length && (
              <div className="p-3 text-muted" role="status">
                {state.kind === "error" ? (
                  <>
                    Search unavailable.{" "}
                    <button onClick={retry} className="text-accent">
                      Retry
                    </button>
                  </>
                ) : state.kind === "unpublished" ? (
                  "No topics published yet."
                ) : state.kind === "loading" ? (
                  "Loading topics…"
                ) : q.trim() ? (
                  "No matching topics."
                ) : (
                  "Type a topic or category."
                )}
              </div>
            )}
          </div>
        </div>
      </div>
    </header>
  );
}
