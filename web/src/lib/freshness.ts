import type { FreshnessData } from "./contracts";
import { formatDate, formatInteger } from "./format";
export type Freshness =
  | { kind: "loading" }
  | { kind: "unpublished" }
  | { kind: "published"; body: FreshnessData }
  | { kind: "error"; message: string };
export function describeFreshness(state: Freshness, referenceDate = new Date()) {
  switch (state.kind) {
    case "loading":
      return "Checking data status…";
    case "unpublished":
      return "No dataset has been published yet.";
    case "error":
      return "Could not check data status (" + state.message + ").";
    case "published": {
      const { latest_complete_date, topic_count, missing_topic_count } = state.body;
      const age =
        Date.parse(referenceDate.toISOString().slice(0, 10)) - Date.parse(latest_complete_date);
      return (
        (age > 3 * 86400000 ? "Stale · " : "") +
        "Data through " +
        formatDate(latest_complete_date) +
        " · " +
        formatInteger(topic_count) +
        (topic_count === 1 ? " tracked topic" : " tracked topics") +
        (missing_topic_count ? " · " + formatInteger(missing_topic_count) + " missing" : "")
      );
    }
  }
}
