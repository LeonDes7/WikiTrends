import { useState, useEffect } from "react";
import { sendPendingSearch } from "../lib/pendingSearch";
const links = [
  ["Rankings", "/weekly/"],
  ["Compare", "/article/?compare=1"],
  ["About", "/about/"],
] as const;
export default function WeeklyHeader({ path }: { path: string }) {
  const [menu, setMenu] = useState(false);
  const [compare, setCompare] = useState(false);
  useEffect(() => {
    const sync = () => {
      const params = new URLSearchParams(location.search);
      setCompare(params.has("compare") || !!params.get("titles")?.includes("|"));
    };
    sync();
    window.addEventListener("popstate", sync);
    window.addEventListener("article-selection", sync);
    return () => {
      window.removeEventListener("popstate", sync);
      window.removeEventListener("article-selection", sync);
    };
  }, []);
  const active =
    path === "/article/"
      ? compare
        ? 1
        : -1
      : path === "/about/" || path === "/weekly/methodology/"
        ? 2
        : path.startsWith("/weekly/")
          ? 0
          : -1;
  return (
    <header className="mast">
      <div className="wrap bar">
        <a className="brand" href="/weekly/">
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

        <nav id="nav" aria-label="Main" className={menu ? "shown" : ""}>
          {links.map(([label, href], i) => (
            <a key={href} href={href} aria-current={i === active ? "page" : undefined}>
              {label}
            </a>
          ))}
        </nav>
        <form
          className="finder"
          role="search"
          method="dialog"
          onSubmit={(event) => {
            event.preventDefault();
            const q = String(new FormData(event.currentTarget).get("q") ?? "").trim();
            if (!q) return;
            // If storage is blocked, the query cannot be handed over. Send the visitor to the
            // search box instead. The hash carries no query, so nothing about the search reaches the URL.
            location.assign(sendPendingSearch(q) ? "/article/" : "/article/#search-again");
          }}
        >
          <input
            type="search"
            aria-label="Find articles"
            title="Search sends your query and IP address to Wikimedia"
            name="q"
            autoComplete="off"
            placeholder="Search Wikipedia…"
            required
            maxLength={255}
          />
          <button aria-label="Find articles" type="submit">
            →
          </button>
        </form>
      </div>
    </header>
  );
}
