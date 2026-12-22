import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { ApiStatus } from "@/components/api-status";
import type { Health } from "@/lib/api";

const healthy: Health = {
  status: "ok",
  environment: "test",
  database: "ok",
  pgvector_version: "1.0.0",
};

const fetchMock = vi.fn<typeof fetch>();

beforeEach(() => {
  fetchMock.mockReset();
  vi.stubGlobal("fetch", fetchMock);
});

afterEach(cleanup);

test("shows loading, then the healthy state", async () => {
  fetchMock.mockResolvedValue(Response.json(healthy));

  render(<ApiStatus />);

  expect(screen.getByText("Verificando…")).toBeTruthy();
  expect(await screen.findByText("Conectado")).toBeTruthy();
  expect(screen.getByText("1.0.0")).toBeTruthy();
});

test("explains what is missing when the API answers 503", async () => {
  const body: Health = {
    ...healthy,
    status: "unavailable",
    database: "unavailable",
    pgvector_version: null,
  };
  fetchMock.mockResolvedValue(Response.json(body, { status: 503 }));

  render(<ApiStatus />);

  expect(await screen.findByText("Fora do ar")).toBeTruthy();
  expect(screen.getByText("No ar")).toBeTruthy();
});

test.each([
  ["the network fails or CORS blocks the answer", () => Promise.reject(new TypeError("Failed to fetch"))],
  ["the API answers with an unexpected error", () => Promise.resolve(new Response("", { status: 500 }))],
])("shows a hint when %s", async (_case, answer) => {
  fetchMock.mockImplementation(answer);

  render(<ApiStatus />);

  expect(await screen.findByText(/Não foi possível falar com a API/)).toBeTruthy();
});

test("recovers after checking again", async () => {
  fetchMock.mockRejectedValueOnce(new TypeError("Failed to fetch"));
  fetchMock.mockResolvedValueOnce(Response.json(healthy));
  render(<ApiStatus />);
  await screen.findByText(/Não foi possível falar com a API/);

  await userEvent.click(screen.getByRole("button", { name: "Verificar de novo" }));

  expect(await screen.findByText("Conectado")).toBeTruthy();
  expect(fetchMock).toHaveBeenCalledTimes(2);
});
