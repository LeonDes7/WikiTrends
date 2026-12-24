import { useEffect, useState } from "react";

import { describeFreshness, type Freshness } from "../lib/freshness";

/** Shows the published dataset's freshness, or states plainly that nothing is published yet. */
export default function DataStatus() {
  const [state, setState] = useState<Freshness>({ kind: "loading" });

  useEffect(() => {
    let cancelled = false;
    fetch("/data/v1/meta/freshness.json")
      .then(async (res) => {
        if (res.status === 404) return { kind: "unpublished" } as const;
        if (!res.ok) return { kind: "error", message: `HTTP ${res.status}` } as const;
        const body: unknown = await res.json();
        return { kind: "published", body } as const;
      })
      .catch((err: unknown) => ({ kind: "error", message: String(err) }) as const)
      .then((next) => {
        if (!cancelled) setState(next);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <p className="mt-1 text-muted" aria-live="polite">
      {describeFreshness(state)}
    </p>
  );
}
