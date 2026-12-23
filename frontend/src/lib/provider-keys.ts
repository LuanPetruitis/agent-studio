import { ApiError, request } from "@/lib/api";

export type Provider = "anthropic" | "openai" | "google";

/** Mirrors ProviderKeyResponse in backend/app/schemas/provider_key.py. The key itself never comes. */
export type ProviderKey = { provider: Provider; last_four: string; saved_at: string };

type ProviderInfo = {
  id: Provider;
  name: string;
  company: string;
  createAt: string;
  /** Something to know before creating the key. */
  warning?: string;
};

export const PROVIDERS: ProviderInfo[] = [
  {
    id: "anthropic",
    name: "Claude",
    company: "Anthropic",
    createAt: "https://platform.claude.com/settings/keys",
  },
  {
    id: "openai",
    name: "ChatGPT",
    company: "OpenAI",
    createAt: "https://platform.openai.com/api-keys",
  },
  {
    id: "google",
    name: "Gemini",
    company: "Google",
    createAt: "https://aistudio.google.com/apikey",
    warning:
      "No plano gratuito, o Google usa as conversas para melhorar os produtos dele. No pago, não.",
  },
];

export function listKeys(signal?: AbortSignal): Promise<ProviderKey[]> {
  return request("/provider-keys", { signal });
}

/** The API asks the provider first, and saves only a key that works. */
export function saveKey(provider: Provider, key: string): Promise<ProviderKey> {
  return request(`/provider-keys/${provider}`, { method: "PUT", body: { key } });
}

export function testKey(provider: Provider): Promise<void> {
  return request(`/provider-keys/${provider}/test`, { method: "POST" });
}

export async function deleteKey(provider: Provider): Promise<void> {
  try {
    await request(`/provider-keys/${provider}`, { method: "DELETE" });
  } catch (error) {
    // Already removed in another tab: what the user wanted is done
    if (codeOf(error) !== "key_not_found") throw error;
  }
}

function codeOf(error: unknown): string | undefined {
  return error instanceof ApiError
    ? (error.body as { code?: string } | null)?.code
    : undefined;
}

export function describeKeyError(error: unknown, company: string): string {
  if (!(error instanceof ApiError)) return "Não foi possível falar com a API. Tente de novo.";
  switch (codeOf(error)) {
    case "invalid_key_format":
      return "Isto não parece uma chave de API. Copie a chave inteira, sem espaços no meio.";
    case "key_rejected":
      return `A ${company} não aceitou esta chave. Ela pode estar incompleta ou ter sido revogada.`;
    case "key_without_permission":
      return `A ${company} reconheceu a chave, mas ela não tem permissão para listar os modelos. Ajuste as permissões ou crie outra.`;
    case "provider_unavailable":
      return `Não foi possível conferir a chave com a ${company} agora. Tente de novo em instantes.`;
    case "key_not_found":
      return "Esta chave já foi removida. Recarregue a página.";
    case "key_unreadable":
      return "Esta chave não pode mais ser lida. Cadastre-a de novo em “Trocar”.";
    case "vault_not_configured":
      return "O servidor está sem a chave-mestra (VAULT_KEYS). Rode “make up” para criá-la.";
    default:
      return "A API recusou o pedido. Tente de novo em instantes.";
  }
}
