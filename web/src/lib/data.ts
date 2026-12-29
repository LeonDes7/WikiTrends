import { useEffect, useState } from "react";
import {
  validSlug,
  parseTopic,
  type TopicData,
  parseFreshness,
  parseHome,
  parseIndex,
} from "./contracts";
export type DataState<T> =
  | { kind: "loading" }
  | { kind: "unpublished" }
  | { kind: "ready"; data: T }
  | { kind: "error"; message: string; retry: () => Promise<DataState<T>> };
function resource<T>(path: string, parse: (v: unknown) => T) {
  let cached: Promise<DataState<T>> | undefined;
  async function request(): Promise<DataState<T>> {
    try {
      const res = await fetch("/data/v1/" + path);
      if (res.status === 404) return { kind: "unpublished" };
      if (!res.ok) throw new Error("HTTP " + res.status);
      return { kind: "ready", data: parse(await res.json()) };
    } catch (error) {
      return {
        kind: "error",
        message: error instanceof Error ? error.message : "Data unavailable",
        retry: () => {
          cached = undefined;
          return load();
        },
      };
    }
  }
  function load() {
    return (cached ??= request());
  }
  return load;
}
export const fetchIndex = resource("index.json", parseIndex);
export const fetchFreshness = resource("meta/freshness.json", parseFreshness);
export const fetchHome = resource("home.json", parseHome);

export function useData<T>(load: () => Promise<DataState<T>>, enabled = true) {
  const [state, set] = useState<DataState<T>>({ kind: "loading" });
  useEffect(() => {
    if (!enabled) return;
    let active = true;
    load().then((result) => {
      if (active) set(result);
    });
    return () => {
      active = false;
    };
  }, [enabled, load]);
  function retry() {
    if (state.kind === "error") {
      set({ kind: "loading" });
      state.retry().then(set);
    }
  }
  return { state, retry };
}

const loaders = new Map<string, () => Promise<DataState<TopicData>>>();
export function fetchTopic(slug: string): Promise<DataState<TopicData>> {
  if (!validSlug(slug))
    return Promise.resolve({
      kind: "error",
      message: "Invalid topic slug",
      retry: () => fetchTopic(slug),
    });
  let load = loaders.get(slug);
  if (!load) {
    load = resource("topics/" + slug + ".json", (value) => {
      const data = parseTopic(value);
      if (data.slug !== slug) throw new Error("Topic identity mismatch");
      return data;
    });
    loaders.set(slug, load);
  }
  return load();
}
