import { fetchFreshness, useData } from "../lib/data";
import { describeFreshness } from "../lib/freshness";
export default function DataStatus() {
  const { state, retry } = useData(fetchFreshness);
  return (
    <p aria-live="polite" className="tabular">
      {describeFreshness(state.kind === "ready" ? { kind: "published", body: state.data } : state)}{" "}
      {state.kind === "error" && (
        <button className="text-accent" onClick={retry}>
          Retry
        </button>
      )}
    </p>
  );
}
