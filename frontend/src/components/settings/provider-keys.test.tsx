import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test } from "vitest";

import { ProviderKeys } from "@/components/settings/provider-keys";
import { mockApi } from "@/test-helpers";

afterEach(cleanup);

const KEY = "sk-example-not-a-real-key-1111";
const saved = { provider: "openai", last_four: "1111", saved_at: "2026-12-23T12:00:00Z" };

const card = async (name: string) => within(await screen.findByRole("group", { name }));

async function open(...keys: object[]) {
  const api = mockApi();
  api.answer(keys);
  render(<ProviderKeys />);
  return { api, openai: await card("ChatGPT") };
}

test("offers the three providers and shows only the end of a saved key", async () => {
  const { openai } = await open(saved);

  expect(openai.getByText("1111")).toBeTruthy();
  expect(openai.queryByLabelText("Chave de API")).toBeNull();
  for (const name of ["Claude", "Gemini"]) {
    const field = (await card(name)).getByLabelText<HTMLInputElement>("Chave de API");
    expect(field.type).toBe("password");
    expect(field.autocomplete).toBe("off");
  }
});

test("warns about the free plan of Google before the key is created", async () => {
  await open();

  expect((await card("Gemini")).getByText(/plano gratuito, o Google usa as conversas/)).toBeTruthy();
  expect((await card("Claude")).queryByText(/plano gratuito/)).toBeNull();
});

test("saves a key and forgets what was typed", async () => {
  const { api, openai } = await open();
  api.answer(saved);

  await userEvent.type(openai.getByLabelText("Chave de API"), KEY);
  await userEvent.click(openai.getByRole("button", { name: "Conferir e salvar" }));

  expect(await openai.findByText("Chave conferida e salva.")).toBeTruthy();
  expect(api.calls()[1]).toEqual({
    method: "PUT",
    path: "/provider-keys/openai",
    body: { key: KEY },
  });
  await userEvent.click(openai.getByRole("button", { name: "Trocar" }));
  expect(openai.getByLabelText<HTMLInputElement>("Nova chave").value).toBe("");
});

test.each([
  [422, "invalid_key_format", /não parece uma chave/],
  [422, "key_rejected", /A OpenAI não aceitou esta chave/],
  [422, "key_without_permission", /não tem permissão/],
  [502, "provider_unavailable", /Não foi possível conferir a chave com a OpenAI/],
  [503, "vault_not_configured", /VAULT_KEYS/],
  [500, "other", /A API recusou/],
])("explains %s %s and keeps what was typed", async (status, code, sentence) => {
  const { api, openai } = await open();
  api.answer({ code }, status);

  await userEvent.type(openai.getByLabelText("Chave de API"), KEY);
  await userEvent.click(openai.getByRole("button", { name: "Conferir e salvar" }));

  expect((await openai.findByRole("alert")).textContent).toMatch(sentence);
  expect(openai.getByLabelText<HTMLInputElement>("Chave de API").value).toBe(KEY);
});

test("a refused replacement keeps the previous key on the screen", async () => {
  const { api, openai } = await open(saved);
  api.answer({ code: "key_rejected" }, 422);

  await userEvent.click(openai.getByRole("button", { name: "Trocar" }));
  await userEvent.type(openai.getByLabelText("Nova chave"), KEY);
  await userEvent.click(openai.getByRole("button", { name: "Conferir e salvar" }));
  await openai.findByRole("alert");
  await userEvent.click(openai.getByRole("button", { name: "Cancelar" }));

  expect(openai.getByText("1111")).toBeTruthy();
  expect(openai.queryByRole("alert")).toBeNull();
});

test("tests a saved key", async () => {
  const { api, openai } = await open(saved);
  api.answer(null);
  api.answer({ code: "key_rejected" }, 422);
  api.answer({ code: "key_unreadable" }, 409);
  const press = () => userEvent.click(openai.getByRole("button", { name: "Testar" }));

  await press();
  expect((await openai.findByRole("status")).textContent).toBe("A OpenAI aceitou a chave.");
  expect(api.calls()[1]).toMatchObject({ method: "POST", path: "/provider-keys/openai/test" });

  await press();
  expect((await openai.findByRole("alert")).textContent).toMatch(/revogada/);
  await press();
  await waitFor(() => expect(openai.getByRole("alert").textContent).toMatch(/Trocar/));
});

test("removes a key only after a confirmation", async () => {
  const { api, openai } = await open(saved);

  await userEvent.click(openai.getByRole("button", { name: "Remover" }));
  await userEvent.click(openai.getByRole("button", { name: "Cancelar" }));
  expect(api.calls()).toHaveLength(1);

  api.answer(null);
  await userEvent.click(openai.getByRole("button", { name: "Remover" }));
  await userEvent.click(openai.getByRole("button", { name: "Sim, remover" }));

  expect(await openai.findByLabelText("Chave de API")).toBeTruthy();
  expect(openai.getByRole("status").textContent).toMatch(/revogue também/);
  expect(api.calls()[1]).toMatchObject({ method: "DELETE", path: "/provider-keys/openai" });
});

test("a key already removed in another tab counts as removed", async () => {
  const { api, openai } = await open(saved);
  api.answer({ code: "key_not_found" }, 404);

  await userEvent.click(openai.getByRole("button", { name: "Remover" }));
  await userEvent.click(openai.getByRole("button", { name: "Sim, remover" }));

  expect(await openai.findByLabelText("Chave de API")).toBeTruthy();
});

test("a failure to remove keeps the key on the screen", async () => {
  const { api, openai } = await open(saved);
  api.networkError();

  await userEvent.click(openai.getByRole("button", { name: "Remover" }));
  await userEvent.click(openai.getByRole("button", { name: "Sim, remover" }));

  expect((await openai.findByRole("alert")).textContent).toMatch(/Não foi possível falar/);
  expect(openai.getByText("1111")).toBeTruthy();
});

test("recovers when the list does not load", async () => {
  const api = mockApi();
  api.networkError();
  api.answer([saved]);
  render(<ProviderKeys />);

  await userEvent.click(await screen.findByRole("button", { name: "Tentar de novo" }));

  expect((await card("ChatGPT")).getByText("1111")).toBeTruthy();
});
