/** Spec 03 defines the freshness contract. The indicator currently checks presence only. */
export type Freshness =
  | { kind: "loading" }
  | { kind: "unpublished" }
  | { kind: "published"; body: unknown }
  | { kind: "error"; message: string };

export function describeFreshness(state: Freshness): string {
  switch (state.kind) {
    case "loading":
      return "Checking for published data…";
    case "unpublished":
      return "No dataset has been published yet. The data pipeline is under construction.";
    case "published":
      return "A dataset is published.";
    case "error":
      return `Could not check published data (${state.message}).`;
  }
}
