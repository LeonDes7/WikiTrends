export default function Pager({
  label,
  page,
  pages,
  go,
  more,
  pending = false,
  total,
}: {
  label: string;
  page: number;
  pages: number;
  go: (page: number) => void;
  pending?: boolean;
  total?: number | undefined;
  more?: (() => void) | undefined;
}) {
  if (pages <= 1 && !more) return null;
  const count = more ? total : pages;
  return (
    <nav className="page-picker" aria-label={label + " pages"}>
      <button
        type="button"
        className="btn"
        aria-label="Previous page"
        disabled={pending || !page}
        onClick={() => go(page - 1)}
      >
        ‹
      </button>
      <select
        aria-label={label + " page"}
        value={page + 1}
        disabled={pending || pages === 1}
        onChange={(e) => go(Number(e.target.value) - 1)}
      >
        {Array.from({ length: pages }, (_, i) => (
          <option key={i} value={i + 1}>
            Page {i + 1}
            {count ? " / " + count : ""}
          </option>
        ))}
      </select>
      <button
        type="button"
        className="btn"
        aria-label="Next page"
        disabled={pending || (!more && page === pages - 1)}
        onClick={() => (page === pages - 1 ? more?.() : go(page + 1))}
      >
        ›
      </button>
    </nav>
  );
}
