import { API_URL, request, toApiError } from "@/lib/api";

// These types mirror backend/app/schemas/conversation.py

/** An excerpt that an answer cites. In the text, its number is between double brackets. */
export type Source = {
  number: number;
  /** The document may not exist anymore. */
  document_id: string;
  document_name: string;
  text: string;
  headings: string[];
  first_page: number | null;
  last_page: number | null;
};

export type Message = {
  id: string;
  role: "user" | "assistant";
  text: string;
  created_at: string;
  // Only in the agent's messages
  outcome: "complete" | "truncated" | "refused" | "stopped" | null;
  model: string | null;
  input_tokens: number | null;
  output_tokens: number | null;
  /** Text, because a number would lose precision. null means unknown, not free. */
  cost_usd: string | null;
  latency_ms: number | null;
  first_text_ms: number | null;
  sources: Source[];
};

export type Conversation = {
  id: string;
  agent_id: string;
  agent_version: number;
  model: string;
  welcome_message: string;
  created_at: string;
  messages: Message[];
};

/** An item of the list, without the messages. */
export type ConversationSummary = {
  id: string;
  agent_id: string;
  agent_name: string;
  agent_version: number;
  title: string;
  message_count: number;
  last_message_at: string;
};

export type ProviderErrorCode = "unreachable" | "unavailable" | "rejected";

/** The provider failed and the server saved nothing: the message can be sent again. */
export class ProviderError extends Error {
  constructor(readonly code: ProviderErrorCode) {
    super(`The AI provider failed: ${code}`);
  }
}

// The server sends a sign of life every 15 seconds: a longer silence means the connection died
const SILENCE_LIMIT_MS = 45_000;

export function startConversation(agentId: string): Promise<Conversation> {
  return request(`/agents/${encodeURIComponent(agentId)}/conversations`, { method: "POST" });
}

export function getConversation(id: string, signal?: AbortSignal): Promise<Conversation> {
  return request(`/conversations/${encodeURIComponent(id)}`, { signal });
}

/** The most recently used first. Without an agent, the conversations of all of them. */
export function listConversations(
  agentId: string | null,
  signal?: AbortSignal,
): Promise<ConversationSummary[]> {
  const filter = agentId === null ? "" : `?agent_id=${encodeURIComponent(agentId)}`;
  return request(`/conversations${filter}`, { signal });
}

/**
 * Send a message and call onText for each piece of the answer. Returns the saved answer, whose
 * text replaces the pieces. Aborting the signal stops the model.
 */
export async function sendMessage(
  conversationId: string,
  text: string,
  { onText, signal }: { onText: (piece: string) => void; signal: AbortSignal },
): Promise<Message> {
  const silence = new AbortController();
  let timer = setTimeout(() => silence.abort(), SILENCE_LIMIT_MS);

  try {
    // fetch and not EventSource, which can only make GET requests
    const response = await fetch(
      `${API_URL}/conversations/${encodeURIComponent(conversationId)}/messages`,
      {
        method: "POST",
        credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text }),
        signal: AbortSignal.any([signal, silence.signal]),
      },
    );
    if (!response.ok) throw await toApiError(response);
    if (!response.body) throw new Error("The answer has no body");

    const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
    let buffer = "";
    while (true) {
      const { done, value } = await reader.read();
      if (done) throw new Error("The connection closed before the end of the answer");
      clearTimeout(timer);
      timer = setTimeout(() => silence.abort(), SILENCE_LIMIT_MS);

      // The network cuts anywhere: only what comes before an empty line is a whole event
      const blocks = (buffer + value).split("\n\n");
      buffer = blocks.pop() ?? "";
      for (const block of blocks) {
        const event = parseEvent(block);
        if (event?.name === "text") onText((event.data as { text: string }).text);
        if (event?.name === "done") return event.data as Message;
        if (event?.name === "error") {
          throw new ProviderError((event.data as { code: ProviderErrorCode }).code);
        }
      }
    }
  } finally {
    clearTimeout(timer);
  }
}

function parseEvent(block: string): { name: string; data: unknown } | null {
  let name = "";
  let data = "";
  for (const line of block.split("\n")) {
    if (line.startsWith("event: ")) name = line.slice("event: ".length);
    if (line.startsWith("data: ")) data += line.slice("data: ".length);
  }
  // Signs of life are comments, without name or data
  return name && data ? { name, data: JSON.parse(data) } : null;
}
