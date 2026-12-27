import { expect, it, vi } from "vitest";
import { readActive } from "./pages-gate";

const origin = "https://abcd1234.wikitrends.pages.dev";
const env = { CF_ACCESS_CLIENT_ID: "test-id", CF_ACCESS_CLIENT_SECRET: "test-secret" };
const file = "meta/weeks.json";

it("authenticates the immutable deployment without following redirects", async () => {
  const request = vi.fn(async () => Response.json({ ok: true }));
  await expect(readActive(origin, file, env, request)).resolves.toEqual({ ok: true });
  expect(request).toHaveBeenCalledWith(
    origin + "/data/v2/" + file,
    expect.objectContaining({
      redirect: "manual",
      headers: { "CF-Access-Client-Id": "test-id", "CF-Access-Client-Secret": "test-secret" },
    }),
  );
});

it("rejects unexpected hosts and missing credentials before sending a request", async () => {
  const request = vi.fn(async () => Response.json({}));
  await expect(readActive(origin + ".invalid", file, env, request)).rejects.toThrow();
  await expect(readActive(origin, file, {}, request)).rejects.toThrow();
  expect(request).not.toHaveBeenCalled();
});

it.each([302, 401, 403])("blocks publication on HTTP %i", async (status) => {
  const request = vi.fn(async () => new Response(null, { status }));
  await expect(readActive(origin, file, env, request)).rejects.toThrow("HTTP " + status);
  expect(request).toHaveBeenCalledTimes(1);
});
