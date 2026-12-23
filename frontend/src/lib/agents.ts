import { ApiError, request } from "@/lib/api";
import { type Provider, PROVIDERS } from "@/lib/provider-keys";
import { describeFields } from "@/lib/validation";

// These types mirror backend/app/schemas/agent.py and backend/app/llm/catalog.py

export type ModelId =
  | "claude-opus-5-6"
  | "claude-sonnet-5-6"
  | "claude-haiku-5-5"
  | "gpt-6.3-astra"
  | "gpt-6.2-sol"
  | "gpt-6-luna"
  | "gemini-4-carbon"
  | "gemini-4-neon"
  | "gemini-helium";
export type Effort = "low" | "medium" | "high" | "xhigh" | "max";

export type AgentConfig = {
  goal: string;
  tone: string;
  language: string;
  welcome_message: string;
  system_prompt: string;
  model: ModelId;
  effort: Effort;
  max_tokens: number;
};

export type AgentVersion = {
  id: string;
  number: number;
  created_at: string;
  config: AgentConfig;
};

export type Agent = {
  id: string;
  name: string;
  slug: string;
  created_at: string;
  archived_at: string | null;
  current_version: AgentVersion;
};

export type AgentSummary = {
  id: string;
  name: string;
  slug: string;
  created_at: string;
  archived_at: string | null;
  model: string;
  version: number;
};

/** What the form edits: the name is outside the config because renaming creates no version. */
export type AgentDraft = { name: string } & AgentConfig;

type Model = { provider: Provider; name: string; hint: string };

/** From the most capable to the cheapest of each provider. */
export const MODELS: Record<ModelId, Model> = {
  "claude-opus-5-6": {
    provider: "anthropic",
    name: "Claude Opus 5.6",
    hint: "o mais capaz da Anthropic",
  },
  "claude-sonnet-5-6": {
    provider: "anthropic",
    name: "Claude Sonnet 5.6",
    hint: "equilíbrio, metade do preço do Opus",
  },
  "claude-haiku-5-5": {
    provider: "anthropic",
    name: "Claude Haiku 5.5",
    hint: "o mais barato, para perguntas simples",
  },
  "gpt-6.3-astra": {
    provider: "openai",
    name: "GPT-6.3 Astra",
    hint: "o mais capaz da OpenAI, e o mais caro da lista",
  },
  "gpt-6.2-sol": {
    provider: "openai",
    name: "GPT-6.2 Sol",
    hint: "equilíbrio, um quarto do preço do Astra",
  },
  "gpt-6-luna": {
    provider: "openai",
    name: "GPT-6 Luna",
    hint: "o mais barato, para perguntas simples",
  },
  "gemini-4-carbon": {
    provider: "google",
    name: "Gemini 4 Carbon",
    hint: "o mais capaz do Google, só no plano pago",
  },
  "gemini-4-neon": {
    provider: "google",
    name: "Gemini 4 Neon",
    hint: "mais rápido, só no plano pago",
  },
  "gemini-helium": {
    provider: "google",
    name: "Gemini Helium",
    hint: "o mais barato do Google, também no plano gratuito",
  },
};

export const EFFORTS: Record<Effort, string> = {
  low: "Baixo: mais rápido e barato",
  medium: "Médio: recomendado",
  high: "Alto: pensa mais antes de responder",
  xhigh: "Muito alto",
  max: "Máximo: o mais lento e caro",
};

export const LANGUAGES: Record<string, string> = {
  "pt-BR": "Português (Brasil)",
  en: "Inglês",
  es: "Espanhol",
};

/** In the order of the screen. */
export const CONFIG_LABELS: Record<keyof AgentConfig, string> = {
  goal: "Objetivo",
  tone: "Tom de voz",
  language: "Idioma",
  welcome_message: "Mensagem de boas-vindas",
  system_prompt: "Instruções do agente",
  model: "Modelo",
  effort: "Nível de raciocínio",
  max_tokens: "Limite da resposta, em tokens",
};

export function changedFields(before: AgentConfig, after: AgentConfig): (keyof AgentConfig)[] {
  return (Object.keys(CONFIG_LABELS) as (keyof AgentConfig)[]).filter(
    (field) => before[field] !== after[field],
  );
}

/** The value as the form shows it. */
export function describeValue(field: keyof AgentConfig, config: AgentConfig): string {
  switch (field) {
    case "model":
      return modelName(config.model);
    case "effort":
      return EFFORTS[config.effort] ?? config.effort;
    case "language":
      return LANGUAGES[config.language] ?? config.language;
    default:
      return String(config[field]);
  }
}

export function modelName(model: string): string {
  return MODELS[model as ModelId]?.name ?? model;
}

export function providerOf(model: string) {
  const id = MODELS[model as ModelId]?.provider;
  return PROVIDERS.find((provider) => provider.id === id);
}

export function toDraft(agent: Agent): AgentDraft {
  return { name: agent.name, ...agent.current_version.config };
}

function split(draft: AgentDraft): { name: string; config: AgentConfig } {
  const { name, ...config } = draft;
  return { name, config };
}

export function listAgents(archived: boolean, signal?: AbortSignal): Promise<AgentSummary[]> {
  return request(`/agents?archived=${archived}`, { signal });
}

export function getAgent(id: string, signal?: AbortSignal): Promise<Agent> {
  return request(`/agents/${encodeURIComponent(id)}`, { signal });
}

/** Newest first. */
export function listVersions(id: string, signal?: AbortSignal): Promise<AgentVersion[]> {
  return request(`/agents/${encodeURIComponent(id)}/versions`, { signal });
}

export function createAgent(draft: AgentDraft): Promise<Agent> {
  return request("/agents", { method: "POST", body: split(draft) });
}

/** baseVersion is the version the user was looking at: the API refuses it if there is a newer one. */
export function updateAgent(id: string, draft: AgentDraft, baseVersion: number): Promise<Agent> {
  return request(`/agents/${encodeURIComponent(id)}`, {
    method: "PUT",
    body: { ...split(draft), base_version: baseVersion },
  });
}

export function setAgentArchived(id: string, archived: boolean): Promise<Agent> {
  const action = archived ? "archive" : "unarchive";
  return request(`/agents/${encodeURIComponent(id)}/${action}`, { method: "POST" });
}

export type SaveError =
  | { kind: "fields"; fields: Partial<Record<keyof AgentDraft, string>> }
  | { kind: "conflict"; currentVersion: number }
  | { kind: "other"; message: string };

export function describeSaveError(error: unknown, draft: AgentDraft): SaveError {
  if (error instanceof ApiError) {
    const body = error.body as { detail?: unknown; current_version?: unknown } | null;

    if (error.status === 409 && typeof body?.current_version === "number") {
      return { kind: "conflict", currentVersion: body.current_version };
    }
    const fields = describeFields(error, Object.keys(draft) as (keyof AgentDraft)[]);
    if (fields) return { kind: "fields", fields };
    if (error.status === 401) {
      return { kind: "other", message: "Sua sessão terminou. Entre de novo para salvar." };
    }
    if (error.status === 404) return { kind: "other", message: "Este agente não existe mais." };
    return { kind: "other", message: "A API recusou o pedido. Tente de novo em instantes." };
  }
  return { kind: "other", message: "Não foi possível falar com a API. Nada foi perdido: tente de novo." };
}
