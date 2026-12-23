import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { AuthGate, useUser } from "@/components/auth/auth-gate";
import { UserMenu } from "@/components/auth/user-menu";
import { listAgents } from "@/lib/agents";
import * as auth from "@/lib/auth";
import { mockRoutes } from "@/test-helpers";

const ana = { id: "u1", email: "ana@example.com", created_at: "2026-12-23T12:00:00Z" };
const bob = { ...ana, id: "u2", email: "bob@example.com" };
const refusal = (status: number, body: object) => Response.json(body, { status });
const signedOut = () => refusal(401, { code: "not_signed_in" });

const restart = vi.spyOn(auth, "restartApp");
beforeEach(() => {
  restart.mockReset().mockImplementation(() => {});
});
afterEach(cleanup);

const field = (label: string) => screen.getByLabelText<HTMLInputElement>(label);
const button = (name: string) => screen.getByRole<HTMLButtonElement>("button", { name });

function App() {
  return (
    <>
      <p>Olá, {useUser().email}</p>
      <input aria-label="Rascunho" />
      <button onClick={() => listAgents(false).catch(() => {})}>Carregar</button>
      <UserMenu />
    </>
  );
}

function open(routes: Record<string, unknown>) {
  const api = mockRoutes(routes);
  render(
    <AuthGate>
      <App />
    </AuthGate>,
  );
  return api;
}

async function fill(email: string, password: string) {
  await userEvent.clear(field("E-mail"));
  await userEvent.type(field("E-mail"), email);
  await userEvent.type(field("Senha"), password);
}

test("who is already signed in goes straight to the app", async () => {
  open({ "GET /auth/me": ana });

  await screen.findByText("Olá, ana@example.com");
});

test("shows nothing of the app before signing in", async () => {
  const api = open({ "GET /auth/me": signedOut(), "POST /auth/login": ana });
  await screen.findByRole("heading", { name: "Entrar" });
  expect(screen.queryByText(/Olá/)).toBeNull();
  expect(field("Senha").autocomplete).toBe("current-password");

  await fill("ana@example.com", "uma frase longa{Enter}");

  await screen.findByText("Olá, ana@example.com");
  expect(api.calls).toEqual(["GET /auth/me", "POST /auth/login"]);
});

test("creates an account", async () => {
  const api = open({ "GET /auth/me": signedOut(), "POST /auth/signup": ana });
  await userEvent.click(await screen.findByRole("button", { name: "Criar conta" }));
  expect(field("Senha").autocomplete).toBe("new-password");
  expect(screen.getByText(/No mínimo 12 caracteres/)).toBeTruthy();

  await fill("ana@example.com", "uma frase longa");
  await userEvent.click(button("Criar conta"));

  await screen.findByText("Olá, ana@example.com");
  expect(api.calls.at(-1)).toBe("POST /auth/signup");
});

test.each([
  ["Entrar", 401, "invalid_credentials", /E-mail ou senha incorretos/],
  ["Criar conta", 409, "email_taken", /Já existe uma conta/],
])("explains a refusal when the button is %s", async (label, status, code, explanation) => {
  open({
    "GET /auth/me": signedOut(),
    "POST /auth/login": refusal(status, { code }),
    "POST /auth/signup": refusal(status, { code }),
  });
  await screen.findByLabelText("Senha");
  if (label === "Criar conta") await userEvent.click(button(label));

  await fill("ana@example.com", "uma frase longa");
  await userEvent.click(button(label));

  expect((await screen.findByRole("alert")).textContent).toMatch(explanation);
  expect(field("E-mail").value).toBe("ana@example.com");
  expect(button(label).disabled).toBe(false);
});

test("shows each invalid field", async () => {
  const detail = [
    { type: "value_error", loc: ["body", "email"], ctx: { reason: "…" } },
    { type: "too_short", loc: ["body", "password"], ctx: { min_length: 12 } },
  ];
  open({ "GET /auth/me": signedOut(), "POST /auth/signup": refusal(422, { detail }) });
  await userEvent.click(await screen.findByRole("button", { name: "Criar conta" }));

  await userEvent.click(button("Criar conta"));

  await screen.findByText("Digite um e-mail válido.");
  expect(screen.getByText("Use no mínimo 12 caracteres.")).toBeTruthy();
  expect(field("Senha").getAttribute("aria-invalid")).toBe("true");
});

/** Ana was typing something when her session ended. */
async function expire(next: object) {
  const api = open({
    "GET /auth/me": ana,
    "GET /agents?archived=false": signedOut(),
    "POST /auth/login": next,
  });
  await userEvent.type(await screen.findByLabelText("Rascunho"), "texto importante");
  await userEvent.click(button("Carregar"));
  await screen.findByText(/Sua sessão terminou/);
  return api;
}

test("when the session ends, asks to sign in again without losing what was typed", async () => {
  await expire(ana);
  expect(field("E-mail").value).toBe("ana@example.com");
  expect(field("Rascunho").closest(".hidden")).not.toBeNull();

  await userEvent.type(field("Senha"), "uma frase longa{Enter}");

  await waitFor(() => expect(screen.queryByLabelText("Senha")).toBeNull());
  expect(field("Rascunho").value).toBe("texto importante");
  expect(field("Rascunho").closest(".hidden")).toBeNull();
  expect(restart).not.toHaveBeenCalled();
});

test("when another person signs in, nothing of the previous one stays", async () => {
  await expire(bob);

  await fill("bob@example.com", "outra frase longa{Enter}");

  await waitFor(() => expect(restart).toHaveBeenCalledOnce());
  expect(field("Rascunho").closest(".hidden")).not.toBeNull(); // still not visible to Bob
});

test("signing out tells the server and starts from zero", async () => {
  const api = open({
    "GET /auth/me": ana,
    "POST /auth/logout": new Response(null, { status: 204 }),
  });

  await userEvent.click(await screen.findByRole("button", { name: "Sair" }));

  await waitFor(() => expect(restart).toHaveBeenCalledOnce());
  expect(api.calls).toContain("POST /auth/logout");
});

test("does not pretend to have signed out when the server did not answer", async () => {
  open({ "GET /auth/me": ana });

  await userEvent.click(await screen.findByRole("button", { name: "Sair" }));

  expect((await screen.findByRole("alert")).textContent).toBe("Não foi possível sair.");
  expect(restart).not.toHaveBeenCalled();
});

test("an API that does not answer is not the same as being signed out", async () => {
  const api = open({});
  await screen.findByText("Não foi possível falar com a API.");
  expect(screen.queryByLabelText("Senha")).toBeNull();

  api.routes["GET /auth/me"] = ana;
  await userEvent.click(button("Tentar de novo"));

  await screen.findByText("Olá, ana@example.com");
});

test("every request takes the session cookie", async () => {
  const fetchMock = vi.fn(async () => Response.json(ana));
  vi.stubGlobal("fetch", fetchMock);
  const { sendMessage } = await import("@/lib/chat");

  await auth.getUser();
  await sendMessage("c1", "Oi", { onText: () => {}, signal: new AbortController().signal }).catch(
    () => {},
  );

  const options = fetchMock.mock.calls.map((call) => (call as unknown[])[1] as RequestInit);
  expect(options.map((option) => option.credentials)).toEqual(["include", "include"]);
});
