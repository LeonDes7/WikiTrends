import { validSlug } from "./contracts";
import { ranges, grains, type RangeKey, type GrainKey, type Mode } from "./series";
export interface Comparison {
  topics: string[];
  range: RangeKey;
  grain: GrainKey;
  mode: Mode;
}
const unique = (slugs: string[]) => [...new Set(slugs.filter(validSlug))].slice(0, 3);
export function parseCompare(query: string): Comparison {
  const params = new URLSearchParams(query);
  return {
    topics: unique((params.get("topics") ?? "").split(",")),
    range: ranges.find((r) => r === params.get("range")) ?? "90d",
    grain: grains.find((g) => g === params.get("grain")) ?? "daily",
    mode: params.get("mode") === "normalized" ? "normalized" : "absolute",
  };
}
export const serializeCompare = ({ topics, range, grain, mode }: Comparison) =>
  "?topics=" + unique(topics).join(",") + "&" + new URLSearchParams({ range, grain, mode });
export const compareHref = (slugs: string[]) => "/compare/?topics=" + unique(slugs).join(",");
