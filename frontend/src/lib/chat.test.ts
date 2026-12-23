import { afterEach, expect, test, vi } from "vitest";

import { ApiError } from "@/lib/api";
import { ProviderError, sendMessage } from "@/lib/chat";
import { mockApi, reply } from "@/test-helpers";

afterEach(() => vi.useRealTimers());

function start() {
  const pieces: string[] = [];
  const controller = new AbortController();
  const result = sendMessage("c1", "Oi", {
    onText: (piece) => pieces.push(piece),
    signal: controller.signal,
  });
  result.catch(() => {}); // each test looks at the failure when it wants
  return { pieces, controller, result };
}

test("delivers the pieces and returns the saved answer", async () => {
  const api = mockApi();
  const stream = api.stream();
  const { pieces, result } = start();

  stream.send("text", { text: "Olá, " });
  stream.send("text", { text: "tudo\n\nbem?" });
  stream.send("done", reply);

  expect(await result).toEqual(reply);
  expect(pieces).toEqual(["Olá, ", "tudo\n\nbem?"]);
  expect(api.calls()[0]).toMatchObject({
    method: "POST",
    path: "/conversations/c1/messages",
    body: { text: "Oi" },
  });
});

test("puts together events cut at any byte, even inside a character", async () => {
  const stream = mockApi().stream();
  const { pieces, result } = start();
  const text = `: ping\n\nevent: text\ndata: {"text":"ação 🙂"}\n\nevent: done\ndata: ${JSON.stringify(reply)}\n\n`;

  for (const byte of new TextEncoder().encode(text)) stream.bytes(new Uint8Array([byte]));

  expect(await result).toEqual(reply);
  expect(pieces).toEqual(["ação 🙂"]);
});

test("a failure of the provider keeps its code", async () => {
  const stream = mockApi().stream();
  const { result } = start();

  stream.send("error", { code: "unavailable", detail: "…" });

  await expect(result).rejects.toEqual(new ProviderError("unavailable"));
  await expect(result).rejects.toMatchObject({ code: "unavailable" });
});

test("a connection that closes early is a failure, not a short answer", async () => {
  const stream = mockApi().stream();
  const { result } = start();

  stream.send("text", { text: "Olá" });
  stream.cut();

  await expect(result).rejects.toThrow(/closed before the end/);
});

test("a refused request is an ApiError", async () => {
  mockApi().answer({ detail: "…" }, 409);

  await expect(start().result).rejects.toBeInstanceOf(ApiError);
});

test("gives up after a long silence, and signs of life avoid it", async () => {
  vi.useFakeTimers();
  const stream = mockApi().stream();
  const { result } = start();
  let failed = false;
  result.catch(() => (failed = true));

  for (let i = 0; i < 4; i++) {
    await vi.advanceTimersByTimeAsync(15_000);
    stream.bytes(new TextEncoder().encode(": ping\n\n"));
  }
  await vi.advanceTimersByTimeAsync(44_000);
  expect(failed).toBe(false);

  await vi.advanceTimersByTimeAsync(2_000);
  expect(failed).toBe(true);
});
