import { ApiError, request } from "@/lib/api";
import { describeIssue, type ValidationIssue } from "@/lib/validation";

// These types mirror backend/app/schemas/tool.py

export type AuthKind = "none" | "bearer" | "header" | "query";

/** The token never comes back: only its end, and only when it is long enough. */
export type Integration = {
  id: string;
  name: string;
  base_url: string;
  auth_kind: AuthKind;
  auth_name: string | null;
  token_last_four: string | null;
  created_at: string;
};

export type ToolParameter = {
  name: string;
  description: string;
  type: "string" | "integer" | "number" | "boolean" | "date";
  location: "path" | "query";
  required: boolean;
  choices: string[] | null;
};

type ToolSave = {
  integration_id: string;
  name: string;
  description: string;
  path: string;
  parameters: ToolParameter[];
  enabled: boolean;
};

export type Tool = ToolSave & {
  id: string;
  method: "GET";
  created_at: string;
  /** All that the model knows about the tool. */
  definition: { name: string; description: string; input_schema: unknown };
};

export type ToolResult = {
  outcome:
    | "ok"
    | "api_error"
    | "invalid_arguments"
    | "blocked"
    | "redirected"
    | "not_text"
    | "timeout"
    | "unreachable";
  status: number | null;
  text: string;
  truncated: boolean;
  duration_ms: number;
};

export type IntegrationDraft = {
  name: string;
  base_url: string;
  auth_kind: AuthKind;
  auth_name: string;
  token: string;
};

/** For the person, a list of options is a kind of value. For the API, a string with choices. */
export type ParameterKind = ToolParameter["type"] | "choice";

export type ParameterDraft = {
  key: number;
  name: string;
  description: string;
  kind: ParameterKind;
  required: boolean;
  /** One per line. */
  choices: string;
};

export type ToolDraft = {
  name: string;
  description: string;
  path: string;
  parameters: ParameterDraft[];
};

/** A sentence for each field, such as "path" or "parameters.0.name", or one for them all. */
export type FormProblem = { fields: Record<string, string>; message?: string };

// The call alone may take 15 seconds
const TEST_TIMEOUT_MS = 25_000;

const integrations = (agentId: string) => `/agents/${encodeURIComponent(agentId)}/integrations`;
const tools = (agentId: string) => `/agents/${encodeURIComponent(agentId)}/tools`;

export async function loadTools(agentId: string, signal?: AbortSignal) {
  const [apis, list] = await Promise.all([
    request<Integration[]>(integrations(agentId), { signal }),
    request<Tool[]>(tools(agentId), { signal }),
  ]);
  return { integrations: apis, tools: list };
}

export function saveIntegration(agentId: string, draft: IntegrationDraft, id?: string) {
  const { name, base_url, auth_kind, auth_name, token } = draft;
  const body = {
    name,
    base_url: base_url.trim(),
    auth_kind,
    auth_name: needsName(auth_kind) ? auth_name.trim() : null,
    // Without it, the API keeps the saved one
    ...(auth_kind !== "none" && token.trim() !== "" && { token }),
  };
  return request<Integration>(id ? `${integrations(agentId)}/${id}` : integrations(agentId), {
    method: id ? "PUT" : "POST",
    body,
  });
}

function saveTool(agentId: string, body: ToolSave, id?: string) {
  return request<Tool>(id ? `${tools(agentId)}/${id}` : tools(agentId), {
    method: id ? "PUT" : "POST",
    body,
  });
}

export function saveToolDraft(
  agentId: string,
  integrationId: string,
  draft: ToolDraft,
  tool?: Tool,
) {
  const places = placesOf(draft.path);
  const body: ToolSave = {
    integration_id: integrationId,
    name: draft.name.trim(),
    description: draft.description,
    path: draft.path.trim(),
    parameters: draft.parameters.map(({ name, description, kind, required, choices }) => {
      const inPath = places.includes(name.trim());
      return {
        name: name.trim(),
        description,
        type: kind === "choice" ? "string" : kind,
        location: inPath ? "path" : "query",
        required: required || inPath,
        choices: kind === "choice" ? linesOf(choices) : null,
      };
    }),
    enabled: tool?.enabled ?? true,
  };
  return saveTool(agentId, body, tool?.id);
}

export function setEnabled(agentId: string, tool: Tool, enabled: boolean) {
  const { integration_id, name, description, path, parameters } = tool;
  const body = { integration_id, name, description, path, parameters, enabled };
  return saveTool(agentId, body, tool.id);
}

async function remove(path: string): Promise<void> {
  try {
    await request(path, { method: "DELETE" });
  } catch (error) {
    // Already deleted in another tab: what the person wanted is done
    if (!(error instanceof ApiError && error.status === 404)) throw error;
  }
}

export const deleteIntegration = (agentId: string, id: string) =>
  remove(`${integrations(agentId)}/${id}`);
export const deleteTool = (agentId: string, id: string) => remove(`${tools(agentId)}/${id}`);

/** Makes the real call. The values are what was typed, by parameter. */
export function testTool(agentId: string, tool: Tool, values: Record<string, string>) {
  const typed = tool.parameters.filter(({ name }) => (values[name] ?? "") !== "");
  const args = typed.map((item) => [item.name, toValue(item, values[item.name])]);
  return request<ToolResult>(`${tools(agentId)}/${tool.id}/test`, {
    method: "POST",
    body: { arguments: Object.fromEntries(args) },
    timeout: TEST_TIMEOUT_MS,
  });
}

const isNumber = (text: string) => text.trim() !== "" && Number.isFinite(Number(text));

function toValue({ type }: ToolParameter, text: string): unknown {
  if (type === "boolean") return text === "true";
  // What is not a number goes as it is, and the API explains the problem
  if (type === "integer" || type === "number") return isNumber(text) ? Number(text) : text;
  return text;
}

export const needsName = (kind: AuthKind) => kind === "header" || kind === "query";
export const linesOf = (text: string) =>
  text
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean);
/** The names between braces: /rooms/{id} has one. */
export const placesOf = (path: string) =>
  [...path.matchAll(/\{([^{}]+)\}/g)].map(([, name]) => name);

let keys = 0;
export const newParameter = (name = ""): ParameterDraft => ({
  key: ++keys,
  name,
  description: "",
  kind: "string",
  required: true,
  choices: "",
});

export function toToolDraft(tool?: Tool): ToolDraft {
  return {
    name: tool?.name ?? "",
    description: tool?.description ?? "",
    path: tool?.path ?? "/",
    parameters: (tool?.parameters ?? []).map((item) => ({
      key: ++keys,
      name: item.name,
      description: item.description,
      kind: item.choices ? "choice" : item.type,
      required: item.required,
      choices: item.choices?.join("\n") ?? "",
    })),
  };
}

const TOOL_RULES: Record<string, string> = {
  name: "Use só letras minúsculas sem acento, números e _, começando por uma letra. Exemplo: consultar_reserva.",
  path: "Comece com / e não use espaços, acentos nem “?”. Exemplo: /reservas/{codigo}.",
  "parameter.name": "Use só letras sem acento, números, ponto, _ e -.",
};

/** What depends on more than one field, which the API would refuse without saying where. */
export function findToolProblems({ path, parameters }: ToolDraft): Record<string, string> {
  const problems: Record<string, string> = {};
  const names = parameters.map(({ name }) => name.trim());
  const places = placesOf(path);
  const missing = places.find((place) => !names.includes(place));
  const repeated = places.find((place, index) => places.indexOf(place) !== index);
  if (missing) problems.path = `Falta explicar {${missing}} nos parâmetros abaixo.`;
  else if (repeated) problems.path = `{${repeated}} só pode aparecer uma vez.`;
  else if (path.split("/").some((part) => [".", ".."].includes(part.trim()))) {
    problems.path = TOOL_RULES.path;
  }
  names.forEach((name, index) => {
    if (name && names.indexOf(name) !== index) {
      problems[`parameters.${index}.name`] = "Já existe um parâmetro com este nome.";
    }
  });
  parameters.forEach(({ kind, choices }, index) => {
    const options = linesOf(choices);
    if (kind === "choice" && new Set(options).size !== options.length) {
      problems[`parameters.${index}.choices`] = "Há opções repetidas.";
    }
  });
  return problems;
}

const codeOf = (error: ApiError) => (error.body as { code?: string } | null)?.code ?? "";

const MESSAGES: Record<string, string> = {
  too_many_integrations: "O agente já tem 10 APIs. Apague alguma para cadastrar outra.",
  too_many_tools: "O agente já tem 30 ferramentas. Apague alguma para cadastrar outra.",
  integration_not_found: "Esta API foi apagada em outro lugar. Recarregue a página.",
  tool_not_found: "Esta ferramenta foi apagada em outro lugar. Recarregue a página.",
  key_unreadable: "O token salvo não pode mais ser lido. Edite a API e digite-o de novo.",
  vault_not_configured:
    "O servidor está sem a chave-mestra (VAULT_KEYS). Rode “make up” para criá-la.",
};

/** For what is not about a field. */
export function describeToolError(error: unknown): string {
  if (!(error instanceof ApiError)) return "Não foi possível falar com a API. Tente de novo.";
  if (error.status === 401) return "Sua sessão terminou. Entre de novo para continuar.";
  return MESSAGES[codeOf(error)] ?? "A API recusou o pedido. Tente de novo em instantes.";
}

function issuesOf(error: unknown): ValidationIssue[] {
  if (!(error instanceof ApiError) || error.status !== 422) return [];
  const detail = (error.body as { detail?: unknown } | null)?.detail;
  return Array.isArray(detail) ? detail : [];
}

function toProblem(error: unknown, fields: Record<string, string>): FormProblem {
  return Object.keys(fields).length > 0
    ? { fields }
    : { fields, message: describeToolError(error) };
}

export function describeSaveToolError(error: unknown): FormProblem {
  const fields: Record<string, string> = {};
  for (const issue of issuesOf(error)) {
    // body, parameters, 0, choices, 2: the last one is the line of the option
    const path = issue.loc.slice(1, issue.loc[1] === "parameters" ? 4 : 2);
    if (path.length === 0) continue;
    const rule = TOOL_RULES[path[0] === "parameters" ? `parameter.${path[2]}` : path[0]];
    fields[path.join(".")] ??=
      issue.type === "string_pattern_mismatch" && rule ? rule : describeIssue(issue);
  }
  if (error instanceof ApiError && codeOf(error) === "duplicate_tool_name") {
    fields.name = "O agente já tem uma ferramenta com este nome.";
  }
  return toProblem(error, fields);
}

const INTEGRATION_PROBLEMS: Record<string, [string, string]> = {
  invalid_address: [
    "base_url",
    "Use só o endereço da API, sem “?” nem senha. Exemplo: https://api.exemplo.com/v1.",
  ],
  insecure_address: ["base_url", "O endereço precisa começar com https://."],
  invalid_token: ["token", "Isto não parece um token. Copie-o inteiro, sem quebras de linha."],
  token_required: ["token", "Digite o token. Um token salvo não é enviado para outro endereço."],
};

export function describeSaveIntegrationError(error: unknown): FormProblem {
  const fields: Record<string, string> = {};
  for (const issue of issuesOf(error)) {
    const field = issue.loc[1];
    if (field === undefined) {
      // The only rule between fields that the form lets happen
      fields.auth_name = "Este cabeçalho é controlado pelo sistema e não pode levar o token.";
    } else if (field === "auth_name") {
      fields.auth_name = "Use só letras sem acento, números, - e _.";
    } else fields[field] ??= describeIssue(issue);
  }
  const known = error instanceof ApiError && INTEGRATION_PROBLEMS[codeOf(error)];
  if (known) fields[known[0]] = known[1];
  return toProblem(error, fields);
}

export const OUTCOMES: Record<ToolResult["outcome"], string> = {
  ok: "Funcionou",
  api_error: "A API respondeu com erro",
  invalid_arguments: "A chamada não foi feita: há valores errados ou faltando",
  blocked: "Endereço bloqueado: ele aponta para uma rede interna",
  redirected: "A API mandou para outro endereço. Cadastre o endereço final",
  not_text: "A resposta não é texto, e o modelo não conseguiria ler",
  timeout: "A API demorou demais para responder",
  unreachable: "Não foi possível falar com a API. Confira o endereço",
};
