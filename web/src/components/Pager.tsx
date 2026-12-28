export default function Pager({
  label,
  page,
  pages,
  go,
  more,
}: {
  label: string;
  page: number;
  pages: number;
  go: (page: number) => void;
  more?: (() => void) | undefined;
}) {
  if (pages <= 1 && !more) return null;
  function jump(index: number) {
    if (index >= pages) more?.();
    else go(index);
  }
  return (
    <nav className="page-picker" aria-label={label + " pages"}>
      <button
        type="button"
        className="btn"
        aria-label="Previous page"
        disabled={!page}
        onClick={() => go(page - 1)}
      >
        ‹
      </button>
      <select
        aria-label={label + " page"}
        value={page + 1}
        onChange={(e) => jump(Number(e.target.value) - 1)}
      >
        {Array.from({ length: pages }, (_, i) => (
          <option key={i} value={i + 1}>
            Page {i + 1} / {pages}
            {more ? "+" : ""}
          </option>
        ))}
        {more && <option value={pages + 1}>Load more</option>}
      </select>
      <button
        type="button"
        className="btn"
        aria-label="Next page"
        disabled={!more && page === pages - 1}
        onClick={() => jump(page + 1)}
      >
        ›
      </button>
    </nav>
  );
}
