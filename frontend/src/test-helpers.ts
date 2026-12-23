import { vi } from "vitest";

import type { Agent, AgentSummary } from "@/lib/agents";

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

/** Replaces the network. Each call takes the next answer, in order. */
export function mockApi() {
  const fetchMock = vi.fn<typeof fetch>();
  vi.stubGlobal("fetch", fetchMock);
  return {
    answer: (body: unknown, status = 200) =>
      fetchMock.mockResolvedValueOnce(Response.json(body, { status })),
    networkError: () => fetchMock.mockRejectedValueOnce(new TypeError("Failed to fetch")),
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
