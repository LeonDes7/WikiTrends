export default function Pager({
  label,
  page,
  pages,
  go,
}: {
  label: string;
  page: number;
  pages: number;
  go: (page: number) => void;
}) {
  if (pages <= 1) return null;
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
        onChange={(e) => go(Number(e.target.value) - 1)}
      >
        {Array.from({ length: pages }, (_, i) => (
          <option key={i} value={i + 1}>
            Page {i + 1} / {pages}
          </option>
        ))}
      </select>
      <button
        type="button"
        className="btn"
        aria-label="Next page"
        disabled={page === pages - 1}
        onClick={() => go(page + 1)}
      >
        ›
      </button>
    </nav>
  );
}
