import { createHash } from "node:crypto";
import { expect, it, vi } from "vitest";
import { activeReader } from "./pages-gate";

const origin = "https://abcd1234.wikitrends.pages.dev";
const file = "meta/weeks.json";
const hash = (text: string) => createHash("sha256").update(text).digest("hex");
const manifest = JSON.stringify({ [file]: hash("{}") });
const message = "wikitrends-v2-" + hash(manifest);

it("checks production files against the Pages manifest without credentials", async () => {
  const request = vi.fn(async () => new Response("{}"));
  request.mockResolvedValueOnce(new Response(manifest));
  const read = await activeReader(origin, message, request);
  await expect(read(file)).resolves.toEqual({});
  expect(request).toHaveBeenLastCalledWith(
    "https://wikitrends.pages.dev/data/v2/meta/weeks.json?deployment=abcd1234",
    expect.objectContaining({ redirect: "manual", cache: "no-store" }),
  );
});

it("rejects unknown deployments, missing pins and unexpected redirects", async () => {
  const request = vi.fn(async () => new Response(null, { status: 302 }));
  await expect(activeReader(origin + ".invalid", message, request)).rejects.toThrow();
  await expect(activeReader(origin, "", request)).rejects.toThrow();
  expect(request).not.toHaveBeenCalled();
  await expect(activeReader(origin, message, request)).rejects.toThrow("HTTP 302");
});

it("blocks mixed releases and modified files", async () => {
  const request = vi.fn(async () => new Response("[]"));
  await expect(activeReader(origin, message, request)).rejects.toThrow("does not match");
  request.mockResolvedValueOnce(new Response(manifest));
  const read = await activeReader(origin, message, request);
  await expect(read(file)).rejects.toThrow("does not match");
  await expect(read("unknown")).rejects.toThrow("Missing publication checksum");
});
