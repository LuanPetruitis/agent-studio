import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";

import { AgentTools } from "@/components/agents/agent-tools";
import { AgentEditor } from "@/components/agents/edit-agent";
import type { Integration, Tool, ToolParameter, ToolResult } from "@/lib/tools";
import { agent, mockRoutes, savedKeys } from "@/test-helpers";

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn() }) }));
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

const APIS = "/agents/a1/integrations";
const TOOLS = "/agents/a1/tools";

const inn: Integration = {
  id: "i1",
  name: "Pousada",
  base_url: "https://api.inn.com",
  auth_kind: "bearer",
  auth_name: null,
  token_last_four: "9999",
  created_at: "2026-12-29T12:00:00Z",
};
const parameter = (name: string, changes: Partial<ToolParameter> = {}): ToolParameter => ({
  name,
  description: `About ${name}`,
  type: "string",
  location: "query",
  required: true,
  choices: null,
  ...changes,
});
const rooms = (changes: Partial<Tool> = {}): Tool => ({
  id: "t1",
  integration_id: "i1",
  name: "find_rooms",
  description: "Free rooms.",
  method: "GET",
  path: "/rooms",
  parameters: [],
  enabled: true,
  created_at: "2026-12-29T12:00:00Z",
  definition: { name: "find_rooms", description: "Free rooms.", input_schema: {} },
  ...changes,
});

const refusal = (status: number, body: object) => Response.json(body, { status });
const issue = (type: string, ...loc: (string | number)[]) => ({ type, loc: ["body", ...loc] });
const field = (label: string | RegExp) => screen.getByLabelText<HTMLInputElement>(label);
const click = (name: string) => userEvent.click(screen.getByRole("button", { name }));
const help = (label: string) =>
  document.getElementById(field(label).getAttribute("aria-describedby")!)?.textContent;
// { and [ are special keys for userEvent
const type = (label: string, text: string) =>
  userEvent.type(field(label), text.replace(/[{[]/g, "$&$&"));

async function open(
  { apis = [inn], tools = [] }: { apis?: Integration[]; tools?: Tool[] } = {},
  routes: Record<string, unknown> = {},
) {
  const api = mockRoutes({ [`GET ${APIS}`]: apis, [`GET ${TOOLS}`]: tools, ...routes });
  render(<AgentTools agentId="a1" />);
  await waitFor(() => expect(screen.queryByText("Carregando ferramentas…")).toBeNull());
  return api;
}

test("registers an API, and the token leaves the page", async () => {
  const { bodies, routes } = await open({ apis: [] }, { [`POST ${APIS}`]: inn });
  expect(screen.getByText(/Nenhuma API ainda/)).toBeTruthy();

  await click("Cadastrar API");
  expect(field("Token").type).toBe("password");
  await type("Nome da API", "Pousada");
  await type("Endereço base", " https://api.inn.com ");
  await type("Token", "secret-token");
  routes[`GET ${APIS}`] = [inn];
  await click("Salvar API");

  expect(await screen.findByText(/token terminado em 9999/)).toBeTruthy();
  expect(bodies[`POST ${APIS}`]).toEqual({
    name: "Pousada",
    base_url: "https://api.inn.com",
    auth_kind: "bearer",
    auth_name: null,
    token: "secret-token",
  });
  expect(screen.queryByLabelText("Token")).toBeNull();
  expect(document.body.innerHTML).not.toContain("secret-token");
  expect(screen.getByText(/Falta descrever o que o agente pode consultar/)).toBeTruthy();
});

test("each kind of authentication asks only for what it needs", async () => {
  const { bodies } = await open({ apis: [] }, { [`POST ${APIS}`]: inn });
  await click("Cadastrar API");
  await type("Token", "typed-before");

  await userEvent.selectOptions(field("Autenticação"), "header");
  await type("Nome do cabeçalho", "X-Key");
  await userEvent.selectOptions(field("Autenticação"), "query");
  expect(field("Nome do campo no endereço").value).toBe("X-Key");
  await userEvent.selectOptions(field("Autenticação"), "none");
  expect(screen.queryByLabelText("Token")).toBeNull();
  await click("Salvar API");

  await waitFor(() => expect(bodies[`POST ${APIS}`]).toBeTruthy());
  // What was typed before choosing "none" is not sent
  expect(bodies[`POST ${APIS}`]).toEqual({
    name: "",
    base_url: "",
    auth_kind: "none",
    auth_name: null,
  });
});

test("editing an API keeps the saved token when none is typed", async () => {
  const { bodies, routes } = await open(
    { apis: [{ ...inn, auth_kind: "header", auth_name: "X-Key" }] },
    { [`PUT ${APIS}/i1`]: refusal(422, { code: "token_required" }) },
  );

  await click("Editar a API Pousada");
  expect(field("Token").value).toBe("");
  expect(help("Token")).toContain("Deixe vazio para manter o atual");
  await click("Salvar API");

  // Another server: the API asks for the token again
  await waitFor(() => expect(help("Token")).toContain("não é enviado para outro endereço"));
  expect(bodies[`PUT ${APIS}/i1`]).not.toHaveProperty("token");
  expect(bodies[`PUT ${APIS}/i1`]).toMatchObject({ auth_name: "X-Key" });
  await waitFor(() => expect(document.activeElement).toBe(field("Token")));

  routes[`PUT ${APIS}/i1`] = inn;
  await click("Salvar API");
  await waitFor(() => expect(screen.queryByLabelText("Token")).toBeNull());
});

test.each([
  [{ code: "invalid_address" }, "Endereço base", "Use só o endereço"],
  [{ code: "insecure_address" }, "Endereço base", "https://"],
  [{ code: "invalid_token" }, "Token", "não parece um token"],
  [{ detail: [issue("string_too_short", "name")] }, "Nome da API", "Preencha este campo"],
  [{ detail: [issue("string_pattern_mismatch", "auth_name")] }, "Nome do cabeçalho", "sem acento"],
  [{ detail: [issue("value_error")] }, "Nome do cabeçalho", "controlado pelo sistema"],
])("a refused API says what to correct (%#)", async (body, label, text) => {
  await open({ apis: [] }, { [`POST ${APIS}`]: refusal(422, body) });
  await click("Cadastrar API");
  await userEvent.selectOptions(field("Autenticação"), "header");

  await click("Salvar API");

  await waitFor(() => expect(help(label)).toContain(text));
  expect(field(label).getAttribute("aria-invalid")).toBe("true");
});

test.each([
  [refusal(409, { code: "too_many_integrations" }), "já tem 10 APIs"],
  [refusal(503, { code: "vault_not_configured" }), "chave-mestra"],
  [refusal(401, {}), "sessão terminou"],
  [refusal(500, {}), "recusou o pedido"],
  [undefined, "Não foi possível falar com a API"],
])("a failure that is not about a field is also explained (%#)", async (answer, text) => {
  await open({ apis: [] }, { [`POST ${APIS}`]: answer });
  await click("Cadastrar API");
  await type("Nome da API", "Pousada");
  await click("Salvar API");

  expect((await screen.findByRole("alert")).textContent).toContain(text);
  expect(field("Nome da API").value).toBe("Pousada");
});

test("describes a tool, and the place of each parameter comes from the path", async () => {
  const { bodies, routes } = await open({}, { [`POST ${TOOLS}`]: rooms() });

  await click("Adicionar ferramenta em Pousada");
  await type("Nome da ferramenta", "find_rooms");
  await type("Quando usar", "Free rooms.");
  await type("Caminho", "rooms/{code}");
  await click("Explicar {code}");
  const code = within(screen.getByRole("group", { name: "Parâmetro 1" }));
  expect(code.getByLabelText<HTMLInputElement>("Nome").value).toBe("code");
  const required = code.getByLabelText<HTMLInputElement>(/Obrigatório/);
  expect([required.checked, required.disabled]).toEqual([true, true]);
  await userEvent.type(code.getByLabelText("O que é"), "Code of the room");

  await click("Adicionar parâmetro");
  const view = within(screen.getByRole("group", { name: "Parâmetro 2" }));
  await userEvent.type(view.getByLabelText("Nome"), "view");
  await userEvent.type(view.getByLabelText("O que é"), "What is seen");
  await userEvent.selectOptions(view.getByLabelText("Tipo"), "Lista de opções");
  await userEvent.type(view.getByLabelText("Opções"), " sea, front {enter}{enter}garden");
  await userEvent.click(view.getByLabelText(/Obrigatório/));

  routes[`GET ${TOOLS}`] = [rooms()];
  await click("Salvar ferramenta");

  expect(await screen.findByText("find_rooms")).toBeTruthy();
  expect(bodies[`POST ${TOOLS}`]).toEqual({
    integration_id: "i1",
    name: "find_rooms",
    description: "Free rooms.",
    path: "/rooms/{code}",
    parameters: [
      parameter("code", { description: "Code of the room", location: "path" }),
      parameter("view", {
        description: "What is seen",
        required: false,
        choices: ["sea, front", "garden"],
      }),
    ],
    enabled: true,
  });
});

test("editing sends back what was not changed, even when disabled", async () => {
  const tool = rooms({
    path: "/rooms/{code}",
    parameters: [
      parameter("code", { location: "path" }),
      parameter("day", { type: "date", required: false }),
      parameter("view", { choices: ["sea", "garden"] }),
    ],
    enabled: false,
  });
  const { bodies } = await open({ tools: [tool] }, { [`PUT ${TOOLS}/t1`]: tool });
  expect(screen.getByText("desativada")).toBeTruthy();

  await click("Editar find_rooms");
  await click("Salvar ferramenta");

  await waitFor(() => expect(screen.queryByLabelText("Caminho")).toBeNull());
  const { integration_id, name, description, path, parameters, enabled } = tool;
  expect(bodies[`PUT ${TOOLS}/t1`]).toEqual({
    integration_id,
    name,
    description,
    path,
    parameters,
    enabled,
  });
});

test("finds what the API would refuse without saying where", async () => {
  const tool = rooms({
    path: "/rooms/{code}/{code}",
    parameters: [
      parameter("day"),
      parameter("day"),
      parameter("view", { choices: ["sea", "sea"] }),
    ],
  });
  const { calls } = await open({ tools: [tool] });
  await click("Editar find_rooms");

  await click("Salvar ferramenta");
  expect(help("Caminho")).toContain("Falta explicar {code}");
  expect(screen.getByText("Já existe um parâmetro com este nome.")).toBeTruthy();
  expect(screen.getByText("Há opções repetidas.")).toBeTruthy();

  await click("Explicar {code}");
  await click("Salvar ferramenta");
  expect(help("Caminho")).toContain("só pode aparecer uma vez");

  await userEvent.clear(field("Caminho"));
  await type("Caminho", "/rooms/../admin");
  await click("Salvar ferramenta");
  expect(help("Caminho")).toContain("Comece com /");
  expect(calls).toHaveLength(2); // only the lists
});

test("shows the refusal of the API next to each field of the tool", async () => {
  const { routes } = await open(
    {},
    {
      [`POST ${TOOLS}`]: refusal(422, {
        detail: [
          issue("string_pattern_mismatch", "name"),
          issue("string_pattern_mismatch", "path"),
          issue("string_pattern_mismatch", "parameters", 0, "name"),
          issue("string_too_short", "parameters", 0, "choices", 1),
        ],
      }),
    },
  );
  await click("Adicionar ferramenta em Pousada");
  await click("Adicionar parâmetro");
  await userEvent.selectOptions(field("Tipo"), "choice");
  await click("Salvar ferramenta");

  await waitFor(() => expect(help("Nome da ferramenta")).toContain("só letras minúsculas"));
  expect(help("Caminho")).toContain("Comece com /");
  expect(help("Nome")).toContain("Use só letras sem acento");
  expect(help("Opções")).toBe("Preencha este campo.");
  await waitFor(() => expect(document.activeElement).toBe(field("Nome da ferramenta")));

  // Removing one changes the positions, so the errors go too
  await click("Remover o parâmetro 1");
  expect(field("Nome da ferramenta").getAttribute("aria-invalid")).toBe("false");

  routes[`POST ${TOOLS}`] = refusal(409, { code: "duplicate_tool_name" });
  await click("Salvar ferramenta");
  await waitFor(() => expect(help("Nome da ferramenta")).toContain("já tem uma ferramenta"));
});

const answered = (changes: Partial<ToolResult> = {}): ToolResult => ({
  outcome: "ok",
  status: 200,
  text: '{"html":"<b>x</b>"}',
  truncated: false,
  duration_ms: 1234,
  ...changes,
});

test("a test sends each value with its type, and shows what the model will read", async () => {
  const run = `POST ${TOOLS}/t1/test`;
  const tool = rooms({
    parameters: [
      parameter("day", { type: "date" }),
      parameter("guests", { type: "integer" }),
      parameter("price", { type: "number" }),
      parameter("pets", { type: "boolean" }),
      parameter("view", { choices: ["sea", "garden"] }),
      parameter("note", { required: false }),
      parameter("late", { type: "boolean", required: false }), // left empty: not the same as false
    ],
  });
  const { bodies, routes } = await open({ tools: [tool] }, { [run]: answered() });

  await click("Testar find_rooms");
  await userEvent.type(field("day"), "2027-01-15");
  await type("guests", "2");
  await type("price", "10,5");
  await userEvent.selectOptions(field("pets"), "Não");
  await userEvent.selectOptions(field("view"), "sea");
  expect(field("note (opcional)")).toBeTruthy();
  await click("Chamar agora");

  const text = await screen.findByRole("region", { name: "Resposta da chamada" });
  expect(text.textContent).toBe('{"html":"<b>x</b>"}');
  expect(screen.getByText("HTTP 200 · 1.234 ms")).toBeTruthy();
  expect(screen.getByText("Funcionou.")).toBeTruthy();
  expect(bodies[run]).toEqual({
    // "10,5" goes as it was typed: the explanation comes from the API
    arguments: { day: "2027-01-15", guests: 2, price: "10,5", pets: false, view: "sea" },
  });

  routes[run] = answered({ outcome: "timeout", status: null, text: "", truncated: true });
  await click("Chamar agora");
  expect(await screen.findByText(/demorou demais/)).toBeTruthy();
  expect(screen.getByText("Falha")).toBeTruthy();
  expect(screen.getByText("1.234 ms")).toBeTruthy();
  expect(screen.getByText(/foi cortada aqui/)).toBeTruthy();
  expect(screen.getByText("(resposta vazia)")).toBeTruthy();

  routes[run] = refusal(409, { code: "key_unreadable" });
  await click("Chamar agora");
  expect((await screen.findByRole("alert")).textContent).toContain("não pode mais ser lido");
  expect(screen.queryByRole("region", { name: "Resposta da chamada" })).toBeNull();
});

test("a test waits longer than the slowest call", async () => {
  const timeout = vi.spyOn(AbortSignal, "timeout");
  await open({ tools: [rooms()] }, { [`POST ${TOOLS}/t1/test`]: answered() });

  await click("Testar find_rooms");
  await click("Chamar agora");
  await screen.findByText("Funcionou.");

  expect(timeout.mock.lastCall![0]).toBeGreaterThan(15_000);
});

test("disables a tool without changing the rest", async () => {
  const { bodies, routes } = await open(
    { tools: [rooms()] },
    { [`PUT ${TOOLS}/t1`]: refusal(500, {}) },
  );
  await click("Desativar find_rooms");
  expect((await screen.findByRole("alert")).textContent).toContain("recusou o pedido");

  routes[`PUT ${TOOLS}/t1`] = rooms({ enabled: false });
  routes[`GET ${TOOLS}`] = [rooms({ enabled: false })];
  await click("Desativar find_rooms");

  expect(await screen.findByRole("button", { name: "Ativar find_rooms" })).toBeTruthy();
  expect(bodies[`PUT ${TOOLS}/t1`]).toEqual({
    integration_id: "i1",
    name: "find_rooms",
    description: "Free rooms.",
    path: "/rooms",
    parameters: [],
    enabled: false,
  });
});

test("deletes only after a confirmation, and says what goes together", async () => {
  const { calls, routes } = await open(
    { tools: [rooms(), rooms({ id: "t2", name: "find_booking" })] },
    { [`DELETE ${TOOLS}/t1`]: refusal(500, {}), [`DELETE ${APIS}/i1`]: refusal(404, {}) },
  );

  await click("Apagar find_rooms");
  await click("Cancelar");
  await click("Apagar find_rooms");
  expect(calls).toHaveLength(2);
  await click("Sim, apagar");
  expect((await screen.findByRole("alert")).textContent).toContain("Não foi possível apagar");
  routes[`DELETE ${TOOLS}/t1`] = new Response(null, { status: 204 });
  routes[`GET ${TOOLS}`] = [rooms({ id: "t2", name: "find_booking" })];
  await click("Sim, apagar");
  await waitFor(() => expect(screen.queryByText("find_rooms")).toBeNull());

  await click("Apagar a API Pousada");
  expect(screen.getByText(/A ferramenta dela também será apagada/)).toBeTruthy();
  routes[`GET ${APIS}`] = [];
  routes[`GET ${TOOLS}`] = [];
  await click("Sim, apagar"); // 404: already deleted in another tab
  expect(await screen.findByText(/Nenhuma API ainda/)).toBeTruthy();
});

test("a list that does not load can be asked again, and never hides what was loaded", async () => {
  const { routes } = await open({}, { [`GET ${TOOLS}`]: refusal(500, {}) });
  expect(screen.getByRole("alert").textContent).toContain("Não foi possível carregar");
  expect(screen.queryByRole("button", { name: "Cadastrar API" })).toBeNull();

  routes[`GET ${TOOLS}`] = [rooms()];
  await click("Tentar de novo");
  expect(await screen.findByText("find_rooms")).toBeTruthy();
  expect(screen.queryByRole("alert")).toBeNull();

  routes[`GET ${TOOLS}`] = refusal(500, {});
  routes[`PUT ${TOOLS}/t1`] = rooms();
  await click("Desativar find_rooms");
  expect((await screen.findByRole("alert")).textContent).toContain("pode estar desatualizado");
  expect(screen.getByText("find_rooms")).toBeTruthy();
});

test("asks before losing what was typed", async () => {
  await open();
  const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
  const link = document.createElement("a");
  link.href = "#other";
  document.body.append(link);

  await click("Adicionar ferramenta em Pousada");
  await userEvent.click(link);
  expect(confirm).not.toHaveBeenCalled();
  await type("Quando usar", "x");
  await userEvent.click(link);
  expect(confirm).toHaveBeenCalledTimes(1);
  expect(field("Quando usar").value).toBe("x");
  confirm.mockReturnValue(true);
  await userEvent.click(link);
  await waitFor(() => expect(screen.queryByLabelText("Quando usar")).toBeNull());
  link.remove();
});

test("the tab loads the tools only when opened, and keeps what was typed", async () => {
  const { calls } = mockRoutes({
    "GET /agents/a1": agent,
    "GET /provider-keys": savedKeys("anthropic"),
    [`GET ${APIS}`]: [],
    [`GET ${TOOLS}`]: [],
  });
  render(<AgentEditor id="a1" />);
  await screen.findByLabelText("Nome");
  expect(calls).not.toContain(`GET ${TOOLS}`);

  await click("Ferramentas");
  await userEvent.click(await screen.findByRole("button", { name: "Cadastrar API" }));
  await type("Nome da API", "Pousada");
  await click("Configuração");
  await click("Ferramentas");

  expect(field("Nome da API").value).toBe("Pousada");
  await click("Versões");
  expect(field("Nome da API").closest(".hidden")).toBeTruthy();
  expect(calls.filter((call) => call === `GET ${TOOLS}`)).toHaveLength(1);
});

test("each tool appears only under its API", async () => {
  await open({
    apis: [inn, { ...inn, id: "i2", name: "Clima", auth_kind: "none", token_last_four: null }],
    tools: [rooms()],
  });

  const weather = within(screen.getByRole("group", { name: "Clima" }));
  expect(
    within(screen.getByRole("group", { name: "Pousada" })).getByText("find_rooms"),
  ).toBeTruthy();
  expect(weather.queryByText("find_rooms")).toBeNull();
  expect(weather.getByText(/sem autenticação/)).toBeTruthy();
  await click("Apagar a API Clima");
  expect(weather.queryByText(/também ser/)).toBeNull();
});

test("what is in the path is always required, even if it was optional before", async () => {
  const { bodies } = await open({}, { [`POST ${TOOLS}`]: rooms() });
  await click("Adicionar ferramenta em Pousada");
  await click("Adicionar parâmetro");
  await userEvent.click(field(/Obrigatório/));
  await type("Nome", "code");
  await type("Caminho", "rooms/{code}");
  await click("Salvar ferramenta");

  await waitFor(() => expect(bodies[`POST ${TOOLS}`]).toBeTruthy());
  expect(bodies[`POST ${TOOLS}`]).toMatchObject({
    parameters: [{ name: "code", location: "path", required: true }],
  });
});
