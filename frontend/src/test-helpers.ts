import { vi } from "vitest";

import type { Agent, AgentSummary } from "@/lib/agents";
import type { Conversation, ConversationSummary, Message } from "@/lib/chat";
import type { Provider } from "@/lib/provider-keys";

export const agent: Agent = {
  id: "a1",
  name: "Bia",
  slug: "bia",
  created_at: "2026-12-23T12:00:00Z",
  archived_at: null,
  current_version: {
    id: "v1",
    number: 1,
    created_at: "2026-12-23T12:00:00Z",
    config: {
      goal: "",
      tone: "Formal",
      language: "pt-BR",
      welcome_message: "",
      system_prompt: "Ajude.",
      model: "claude-haiku-5-5",
      effort: "low",
      max_tokens: 2000,
    },
  },
};

export const summary: AgentSummary = {
  id: "a1",
  name: "Bia",
  slug: "bia",
  created_at: "2026-12-23T12:00:00Z",
  archived_at: null,
  model: "claude-haiku-5-5",
  version: 3,
};

export function agentAt(version: number, tone: string): Agent {
  const current = agent.current_version;
  return {
    ...agent,
    current_version: { ...current, number: version, config: { ...current.config, tone } },
  };
}

/** The answer of GET /provider-keys. */
export const savedKeys = (...providers: Provider[]) =>
  providers.map((provider) => ({
    provider,
    last_four: "1111",
    saved_at: "2026-12-23T12:00:00Z",
  }));

/**
 * Replaces the network. Each call takes the next answer, in order. With `keys`, the question about
 * the saved keys, which many screens make on the side, is answered apart and not counted.
 */
export function mockApi({ keys }: { keys?: Provider[] } = {}) {
  const fetchMock = vi.fn<typeof fetch>();
  vi.stubGlobal("fetch", (url: string, init?: RequestInit) =>
    keys && url.endsWith("/provider-keys")
      ? Promise.resolve(Response.json(savedKeys(...keys)))
      : fetchMock(url, init),
  );
  return {
    answer: (body: unknown, status = 200) =>
      fetchMock.mockResolvedValueOnce(Response.json(body, { status })),
    /** An answer that arrives in pieces, controlled by the test. */
    stream: () => {
      let controller!: ReadableStreamDefaultController<Uint8Array>;
      const body = new ReadableStream<Uint8Array>({
        start: (created) => void (controller = created),
      });
      fetchMock.mockImplementationOnce(async (_url, init) => {
        init?.signal?.addEventListener("abort", () => controller.error(init.signal?.reason));
        return new Response(body);
      });
      return {
        bytes: (bytes: Uint8Array) => controller.enqueue(bytes),
        send: (event: string, data: unknown) =>
          controller.enqueue(
            new TextEncoder().encode(`event: ${event}\ndata: ${JSON.stringify(data)}\n\n`),
          ),
        cut: () => controller.close(),
      };
    },
    networkError: () => fetchMock.mockRejectedValueOnce(new TypeError("Failed to fetch")),
    signal: (call: number) => fetchMock.mock.calls[call][1]?.signal,
    calls: () =>
      fetchMock.mock.calls.map(([url, init]) => ({
        method: init?.method,
        path: new URL(String(url)).pathname + new URL(String(url)).search,
        body: init?.body ? JSON.parse(String(init.body)) : undefined,
      })),
  };
}

export function validationError(...issues: { field: string; type: string; ctx?: object }[]) {
  return {
    detail: issues.map(({ field, type, ctx }) => ({ type, loc: ["body", "config", field], ctx })),
  };
}

export const question: Message = {
  id: "m1",
  role: "user",
  text: "Oi",
  created_at: "2026-12-23T12:00:00Z",
  outcome: null,
  model: null,
  input_tokens: null,
  output_tokens: null,
  cost_usd: null,
  latency_ms: null,
  first_text_ms: null,
  sources: [],
};

export const reply: Message = {
  ...question,
  id: "m2",
  role: "assistant",
  text: "Olá, tudo bem?",
  outcome: "complete",
  model: "claude-haiku-5-5",
  input_tokens: 1200,
  output_tokens: 30,
  cost_usd: "0.00013500",
  latency_ms: 2340,
  first_text_ms: 900,
};

export function conversationWith(...messages: Message[]): Conversation {
  return {
    id: "c1",
    agent_id: "a1",
    agent_version: 1,
    model: "claude-haiku-5-5",
    welcome_message: "Bem-vindo!",
    created_at: "2026-12-23T12:00:00Z",
    messages,
  };
}

export function listed(id: string, title: string, agentName = "Bia"): ConversationSummary {
  return {
    id,
    agent_id: "a1",
    agent_name: agentName,
    agent_version: 1,
    title,
    message_count: 2,
    last_message_at: "2026-12-23T12:00:00Z",
  };
}

/** Like mockApi, but answers by address: for screens that ask for several things at once. */
export function mockRoutes(routes: Record<string, unknown>) {
  const calls: string[] = [];
  const bodies: Record<string, unknown> = {}; // the last one sent to each address
  vi.stubGlobal("fetch", async (url: string, init?: RequestInit) => {
    const { pathname, search } = new URL(url);
    const key = `${init?.method ?? "GET"} ${pathname}${search}`;
    calls.push(key);
    if (typeof init?.body === "string") bodies[key] = JSON.parse(init.body);
    const found = await routes[key]; // a promise is an answer that takes its time
    if (found instanceof Response) return found.clone();
    if (found === undefined) throw new TypeError(`Failed to fetch ${key}`);
    return Response.json(found);
  });
  return { calls, routes, bodies };
}
