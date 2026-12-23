import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";

import { AgentEditor } from "@/components/agents/edit-agent";
import type { AgentConfig, AgentVersion } from "@/lib/agents";
import { agent, mockApi, validationError } from "@/test-helpers";

vi.mock("@/components/chat/chat", () => ({ Chat: () => null }));

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

const version = (number: number, config: Partial<AgentConfig> = {}): AgentVersion => ({
  id: `v${number}`,
  number,
  created_at: "2026-12-23T12:00:00Z",
  config: { ...agent.current_version.config, ...config },
});
const V1 = version(1, { tone: "Formal", system_prompt: "Ajude sempre." });
const V2 = version(2, { tone: "Alegre", system_prompt: "Ajude sempre." });
const V3 = version(3, { tone: "Alegre", system_prompt: "Ajude às vezes.", model: "claude-opus-5-6" });
const at = (current: AgentVersion) => ({ ...agent, current_version: current });

const button = (name: string | RegExp) => screen.getByRole<HTMLButtonElement>("button", { name });
const item = (number: number) => screen.getAllByRole("listitem").at(-number)!;

/** Open the agent at the newest version, with its history on the screen. */
async function openHistory(versions = [V3, V2, V1]) {
  const api = mockApi({ keys: ["anthropic"] });
  api.answer(at(versions[0]));
  render(<AgentEditor id="a1" />);
  api.answer(versions);
  await userEvent.click(await screen.findByRole("button", { name: "Versões" }));
  await screen.findByText("Versão inicial");
  return api;
}

async function openDetails(number: number) {
  await userEvent.click(button(`Detalhes da versão ${number}`));
}

test("downloads the history only when asked", async () => {
  const api = mockApi({ keys: ["anthropic"] });
  api.answer(at(V3));
  render(<AgentEditor id="a1" />);
  await screen.findByRole("button", { name: "Versões" });

  expect(api.calls()).toHaveLength(1);
});

test("changing tabs keeps what was typed", async () => {
  const api = mockApi({ keys: ["anthropic"] });
  api.answer(at(V1));
  render(<AgentEditor id="a1" />);
  await userEvent.type(await screen.findByLabelText("Tom de voz"), "!");
  api.answer([V1]);

  await userEvent.click(button("Versões"));
  await userEvent.click(button("Configuração"));

  expect(screen.getByLabelText<HTMLInputElement>("Tom de voz").value).toBe("Formal!");
});

test("says what each version changed", async () => {
  await openHistory([version(4, V1.config), V3, V2, V1]);

  expect(item(1).textContent).toContain("Versão inicial");
  expect(item(2).textContent).toContain("Mudou: Tom de voz");
  expect(item(3).textContent).toContain("Mudou: Instruções do agente · Modelo");
  expect(item(4).textContent).toContain("Igual à versão 1");
  expect(within(item(4)).getByText("atual")).toBeTruthy();
  expect(screen.getAllByText("atual")).toHaveLength(1);
});

test("shows the exact words that changed, with the names of the screen", async () => {
  await openHistory();
  await openDetails(3);

  const changes = screen.getByRole("region", { name: "O que mudou da versão 2 para a 3" });
  const marks = [...changes.querySelectorAll("del, ins")].map(
    (mark) => `${mark.tagName} ${mark.lastChild?.textContent}`,
  );
  expect(marks).toContain("DEL Claude Haiku 5.5");
  expect(marks).toContain("INS Claude Opus 5.6");
  expect(marks[0]).toBe("DEL sempre.");
  expect(changes.textContent).not.toContain("Tom de voz");
  expect(screen.queryByRole("button", { name: /Restaurar/ })).toBeNull(); // it is the current one
});

test("shows what restoring would do, from the current version to the old one", async () => {
  await openHistory();
  await openDetails(1);

  const changes = screen.getByRole("region", { name: /se você restaurar a versão 1/ });
  expect(within(changes).getByText("Alegre").tagName).toBe("DEL");
  expect(within(changes).getByText("Formal").tagName).toBe("INS");
});

test("restoring creates a new version with the old configuration", async () => {
  const api = await openHistory();
  await openDetails(1);
  const V4 = version(4, V1.config);
  api.answer(at(V4));
  api.answer([V4, V3, V2, V1]);

  await userEvent.click(button("Restaurar a versão 1"));

  await screen.findByText("Versão 1 restaurada como versão 4.");
  await screen.findByText("Igual à versão 1");
  expect(api.calls()[2]).toMatchObject({
    method: "PUT",
    path: "/agents/a1",
    body: { name: "Bia", base_version: 3, config: V1.config },
  });
  expect(screen.getByText("versão 4")).toBeTruthy();
  expect(screen.getByLabelText<HTMLInputElement>("Tom de voz").value).toBe("Formal");
  expect(button("Salvar alterações").disabled).toBe(true);
});

test("asks before discarding what is not saved in the form", async () => {
  const api = await openHistory();
  await userEvent.type(screen.getByLabelText("Tom de voz"), "!");
  await openDetails(1);
  const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);

  await userEvent.click(button("Restaurar a versão 1"));

  expect(confirm).toHaveBeenCalledOnce();
  expect(api.calls()).toHaveLength(2);
  expect(screen.getByLabelText<HTMLInputElement>("Tom de voz").value).toBe("Alegre!");
});

test("does not ask when there is nothing to lose", async () => {
  const api = await openHistory();
  await openDetails(1);
  const confirm = vi.spyOn(window, "confirm");
  api.networkError();

  await userEvent.click(button("Restaurar a versão 1"));

  await screen.findByRole("alert");
  expect(confirm).not.toHaveBeenCalled();
  expect(button("Restaurar a versão 1").disabled).toBe(false); // can try again
});

test("when someone saved before, restores nothing and shows the new history", async () => {
  const api = await openHistory();
  await openDetails(1);
  const V4 = version(4, { tone: "De outra pessoa" });
  api.answer({ detail: "…", current_version: 4 }, 409);
  api.answer(at(V4));
  api.answer([V4, V3, V2, V1]);

  await userEvent.click(button("Restaurar a versão 1"));

  expect((await screen.findByRole("alert")).textContent).toMatch(/salvou a versão 4 antes/);
  await waitFor(() => expect(screen.getAllByRole("listitem")).toHaveLength(4));
  expect(api.calls().filter((call) => call.method === "PUT")).toHaveLength(1);
});

test("explains when an old version is no longer accepted", async () => {
  const api = await openHistory();
  await openDetails(1);
  api.answer(validationError({ field: "model", type: "literal_error" }), 422);

  await userEvent.click(button("Restaurar a versão 1"));

  expect((await screen.findByRole("alert")).textContent).toMatch(/não são mais aceitos em: Modelo/);
});

test("a version equal to the current one has nothing to restore", async () => {
  await openHistory([version(4, V1.config), V3, V2, V1]);
  await openDetails(1);

  expect(screen.getByText("A configuração é igual à atual.")).toBeTruthy();
  expect(screen.queryByRole("region")).toBeNull(); // no comparison without differences
  expect(screen.queryByRole("button", { name: /Restaurar/ })).toBeNull();
});

test("saving in the form updates the open history", async () => {
  const api = await openHistory([V1]);
  await userEvent.type(screen.getByLabelText("Tom de voz"), "!");
  const saved = version(2, { ...V1.config, tone: "Formal!" });
  api.answer(at(saved));
  api.answer([saved, V1]);

  await userEvent.click(button("Salvar alterações"));

  await screen.findByText("Mudou: Tom de voz");
});

test("recovers when the history cannot be loaded", async () => {
  const api = mockApi({ keys: ["anthropic"] });
  api.answer(at(V1));
  render(<AgentEditor id="a1" />);
  api.networkError();
  await userEvent.click(await screen.findByRole("button", { name: "Versões" }));

  api.answer([V1]);
  await userEvent.click(await screen.findByRole("button", { name: "Tentar de novo" }));

  await screen.findByText("Versão inicial");
  expect(screen.queryByRole("alert")).toBeNull();
});
