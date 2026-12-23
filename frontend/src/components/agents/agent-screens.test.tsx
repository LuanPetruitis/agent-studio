import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { AgentEditor } from "@/components/agents/edit-agent";
import { NewAgent } from "@/components/agents/new-agent";
import { agent, agentAt, mockApi, validationError } from "@/test-helpers";

const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }) }));

beforeEach(() => push.mockReset());
afterEach(cleanup);

const field = (label: string) => screen.getByLabelText<HTMLInputElement>(label);
const button = (name: string) => screen.getByRole<HTMLButtonElement>("button", { name });

async function type(label: string, text: string) {
  await userEvent.clear(field(label));
  await userEvent.type(field(label), text);
}

/** Open the edit screen of an agent at version 1. */
async function openEditor() {
  const api = mockApi({ keys: ["anthropic"] });
  api.answer(agent);
  render(<AgentEditor id="a1" />);
  await screen.findByLabelText("Nome");
  return api;
}

test("creates an agent, opens it and leaves an empty form behind", async () => {
  const api = mockApi({ keys: ["anthropic"] });
  api.answer(agent, 201);
  render(<NewAgent />);

  await type("Nome", "Bia");
  await type("Instruções do agente", "Ajude.");
  await userEvent.click(button("Criar agente"));

  await waitFor(() => expect(push).toHaveBeenCalledWith("/agents/a1"));
  const [call] = api.calls();
  expect(call).toMatchObject({ method: "POST", path: "/agents" });
  expect(call.body).toEqual({
    name: "Bia",
    config: {
      goal: "",
      tone: "",
      language: "pt-BR",
      welcome_message: "",
      system_prompt: "Ajude.",
      model: "claude-opus-5-6",
      effort: "medium",
      max_tokens: 16000,
    },
  });
  await waitFor(() => expect(field("Nome").value).toBe(""));
});

test("offers the models of each provider and warns when its key is missing", async () => {
  const api = mockApi({ keys: ["anthropic"] });
  api.answer(agent, 201);
  render(<NewAgent />);
  const groups = [...field("Modelo").querySelectorAll("optgroup")];
  expect(groups.map((group) => [group.label, group.children.length])).toEqual([
    ["Anthropic", 3],
    ["OpenAI", 3],
    ["Google", 3],
  ]);
  expect(screen.queryByText(/ainda não cadastrou/)).toBeNull();

  await userEvent.selectOptions(field("Modelo"), "gpt-6.2-sol");
  expect(await screen.findByText(/Este modelo é da OpenAI/)).toBeTruthy();

  // only a warning: the agent can be created first and the key saved later
  await type("Nome", "Bia");
  await type("Instruções do agente", "Ajude.");
  await userEvent.click(button("Criar agente"));
  await waitFor(() => expect(api.calls()).toHaveLength(1));
  expect(api.calls()[0].body.config.model).toBe("gpt-6.2-sol");
});

test("shows each error next to its field and focuses the first one", async () => {
  const api = mockApi({ keys: ["anthropic"] });
  // out of the screen order on purpose
  api.answer(
    validationError(
      { field: "system_prompt", type: "string_pattern_mismatch" },
      { field: "name", type: "string_too_short" },
    ),
    422,
  );
  render(<NewAgent />);

  await userEvent.click(button("Criar agente"));

  await screen.findByText("Confira os campos destacados.");
  for (const label of ["Nome", "Instruções do agente"]) {
    expect(field(label).getAttribute("aria-invalid")).toBe("true");
    const help = document.getElementById(field(label).getAttribute("aria-describedby")!);
    expect(help?.textContent).toBe("Preencha este campo.");
  }
  expect(field("Objetivo").getAttribute("aria-invalid")).toBe("false");
  await waitFor(() => expect(document.activeElement).toBe(field("Nome")));
});

test("keeps what was typed when the network fails", async () => {
  mockApi({ keys: ["anthropic"] }).networkError();
  render(<NewAgent />);
  await type("Nome", "Bia");

  await userEvent.click(button("Criar agente"));

  expect((await screen.findByRole("alert")).textContent).toMatch(/Nada foi perdido/);
  expect(field("Nome").value).toBe("Bia");
  expect(push).not.toHaveBeenCalled();
});

test("saves an edit based on the version on the screen", async () => {
  const api = await openEditor();
  expect(button("Salvar alterações").disabled).toBe(true); // nothing changed yet

  await type("Tom de voz", "Alegre");
  api.answer(agentAt(2, "Alegre"));
  await userEvent.click(button("Salvar alterações"));

  await screen.findByText("Alterações salvas.");
  expect(screen.getByText("versão 2")).toBeTruthy();
  expect(button("Salvar alterações").disabled).toBe(true);
  expect(api.calls()[1]).toMatchObject({
    method: "PUT",
    path: "/agents/a1",
    body: { name: "Bia", base_version: 1, config: { tone: "Alegre", system_prompt: "Ajude." } },
  });

  // the next edit starts from the new version
  await type("Tom de voz", "Sério");
  api.answer(agentAt(3, "Sério"));
  await userEvent.click(button("Salvar alterações"));
  await screen.findByText("versão 3");
  expect(api.calls()[2].body.base_version).toBe(2);
});

test("in a conflict, saves over the other version only when asked", async () => {
  const api = await openEditor();
  await type("Tom de voz", "Alegre");
  api.answer({ detail: "…", current_version: 5 }, 409);
  await userEvent.click(button("Salvar alterações"));

  expect((await screen.findByRole("alert")).textContent).toMatch(/salvou a versão 5/);
  expect(field("Tom de voz").value).toBe("Alegre");
  expect(api.calls()).toHaveLength(2);

  api.answer(agentAt(6, "Alegre"));
  await userEvent.click(button("Salvar as minhas por cima"));

  await screen.findByText("versão 6");
  expect(api.calls()[2].body).toMatchObject({ base_version: 5, config: { tone: "Alegre" } });
});

test("in a conflict, can discard the draft and load the other version", async () => {
  const api = await openEditor();
  await type("Tom de voz", "Alegre");
  api.answer({ detail: "…", current_version: 5 }, 409);
  await userEvent.click(button("Salvar alterações"));

  api.answer(agentAt(5, "De outra pessoa"));
  await userEvent.click(await screen.findByRole("button", { name: /Descartar as minhas/ }));

  await screen.findByText("versão 5");
  expect(field("Tom de voz").value).toBe("De outra pessoa");
});

test("asks before leaving only when there is something to lose", async () => {
  await openEditor();
  const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
  const link = document.createElement("a");
  link.href = "#other";
  document.body.append(link);
  const click = () => {
    const event = new MouseEvent("click", { bubbles: true, cancelable: true });
    link.dispatchEvent(event);
    return event.defaultPrevented;
  };
  const closeTab = () => !window.dispatchEvent(new Event("beforeunload", { cancelable: true }));

  expect([click(), closeTab()]).toEqual([false, false]);
  await type("Tom de voz", "Alegre");
  expect([click(), closeTab()]).toEqual([true, true]);
  confirm.mockReturnValue(true);
  expect(click()).toBe(false);
  await waitFor(() => expect(field("Tom de voz").value).toBe("Formal"));

  link.remove();
  confirm.mockRestore();
});

test("an unknown agent has a way back", async () => {
  mockApi({ keys: ["anthropic"] }).answer({ detail: "Agent not found" }, 404);

  render(<AgentEditor id="missing" />);

  await screen.findByText("Agente não encontrado.");
  expect(screen.getByRole("link", { name: "Ver todos os agentes" })).toBeTruthy();
});

test("two forms in the same document do not mix their labels", async () => {
  const { container } = render(
    <>
      <NewAgent />
      <NewAgent />
    </>,
  );

  const ids = [...container.querySelectorAll("[id]")].map((element) => element.id);
  expect(new Set(ids).size).toBe(ids.length);
  expect(screen.getAllByLabelText("Nome")).toHaveLength(2);
});

test("keeps a language that is not on the list", async () => {
  const api = mockApi({ keys: ["anthropic"] });
  const french = structuredClone(agent);
  french.current_version.config.language = "fr";
  api.answer(french);

  render(<AgentEditor id="a1" />);

  await screen.findByLabelText("Nome");
  expect(field("Idioma").value).toBe("fr");
});
