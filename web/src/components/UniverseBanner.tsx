import { formatDate, formatInteger } from "../lib/format";
import { categoryByKey } from "../lib/categories";
export default function UniverseBanner({
  size,
  as_of,
  category,
}: {
  size: number;
  as_of: string;
  category?: string;
}) {
  return (
    <p className="universe tabular">
      Among {formatInteger(size)} tracked {size === 1 ? "topic" : "topics"} · As of{" "}
      {formatDate(as_of)}{" "}
      {category && <span className="pill">{categoryByKey(category)?.displayName}</span>}
    </p>
  );
}
