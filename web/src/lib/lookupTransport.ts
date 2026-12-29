export const limits = { action: 256 * 1024, views: 1024 * 1024 };
// Longest article title or search term sent to Wikimedia. Matches the search input's maxLength.
export const maxTitleLength = 255;
export type FailureKind =
  | "excluded"
  | "not_found"
  | "no_views"
  | "rate_limited"
  | "unavailable"
  | "network"
  | "timeout"
  | "invalid"
  | "too_large";
export class LookupFailure extends Error {
  constructor(
    readonly kind: FailureKind,
    readonly status: number | null = null,
  ) {
    super(kind);
  }
  get retryable() {
    return ["network", "timeout", "unavailable", "rate_limited"].includes(this.kind);
  }
}
export function invalid(): never {
  throw new LookupFailure("invalid");
}
export function object(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== "object" || Array.isArray(value)) invalid();
  return value as Record<string, unknown>;
}
export async function bounded(response: Response, cap: number) {
  if (Number(response.headers.get("Content-Length")) > cap) {
    void response.body?.cancel().catch(() => {});
    throw new LookupFailure("too_large");
  }
  if (!response.body) invalid();
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let size = 0,
    text = "";
  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      size += value.byteLength;
      if (size > cap) {
        void reader.cancel().catch(() => {});
        throw new LookupFailure("too_large");
      }
      text += decoder.decode(value, { stream: true });
    }
  } finally {
    reader.releaseLock();
  }
  try {
    return object(JSON.parse(text + decoder.decode()));
  } catch {
    invalid();
  }
}

export function channel() {
  let queue = Promise.resolve();
  let next = 0;
  return (url: string, type: keyof typeof limits) => {
    const result = queue.then(async () => {
      while (next > Date.now())
        await new Promise((resolve) =>
          setTimeout(resolve, Math.min(2147483647, next - Date.now())),
        );
      next = Date.now() + 1000;
      try {
        const response = await fetch(url, {
          method: "GET",
          credentials: "omit",
          redirect: "error",
          signal: AbortSignal.timeout(15000),
        });
        const status = response.status;
        const header = response.headers.get("Retry-After");
        const delay =
          header === null
            ? NaN
            : /^\d+$/.test(header)
              ? Number(header) * 1000
              : Date.parse(header) - Date.now();
        if (status === 429 || (status === 503 && Number.isFinite(delay))) {
          next = Math.max(
            next,
            Date.now() + Math.max(status === 429 ? 60000 : 0, Number.isFinite(delay) ? delay : 0),
          );
          throw new LookupFailure("rate_limited", status);
        }
        if (!response.ok)
          throw new LookupFailure(
            status === 404 && type === "views" ? "no_views" : "unavailable",
            status,
          );
        return await bounded(response, limits[type]);
      } catch (e) {
        if (e instanceof LookupFailure) throw e;
        throw new LookupFailure(
          e instanceof Error && e.name === "TimeoutError" ? "timeout" : "network",
        );
      }
    });
    queue = result.then(
      () => {},
      () => {},
    );
    return result;
  };
}
