/** States of the published-data indicator. The `published` body is validated against the
 * freshness contract in Spec 05; until then only its presence is reported. */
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
      return "A dataset is published. Freshness details arrive with the data contract (Spec 05).";
    case "error":
      return `Could not check published data (${state.message}).`;
  }
}
