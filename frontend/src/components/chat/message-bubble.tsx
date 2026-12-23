import { modelName } from "@/lib/agents";
import type { Message } from "@/lib/chat";
import { cn } from "@/lib/utils";

/** The text is shown as it is: rendering what a model writes as HTML would be unsafe. */
export function Bubble({ role, text }: { role: Message["role"]; text: string }) {
  return (
    <p
      className={cn(
        "w-fit max-w-[85%] rounded-2xl px-3 py-2 text-sm break-words whitespace-pre-wrap",
        role === "user" ? "ml-auto bg-primary text-primary-foreground" : "bg-muted",
      )}
    >
      {text}
    </p>
  );
}

const OUTCOMES: Partial<Record<NonNullable<Message["outcome"]>, string>> = {
  truncated: "Resposta cortada pelo limite de tokens.",
  refused: "O modelo se recusou a responder.",
  stopped: "Resposta interrompida.",
};

export function MessageBubble({ message }: { message: Message }) {
  const outcome = message.outcome && OUTCOMES[message.outcome];
  return (
    <div className="space-y-1">
      {message.text && <Bubble role={message.role} text={message.text} />}
      {outcome && <p className="text-xs">{outcome}</p>}
      {message.role === "assistant" && (
        <p className="text-xs text-muted-foreground">{describeMetrics(message)}</p>
      )}
    </div>
  );
}

const seconds = (ms: number) =>
  `${(ms / 1000).toLocaleString("pt-BR", { minimumFractionDigits: 1, maximumFractionDigits: 1 })} s`;

export function describeMetrics(message: Message): string {
  const parts = [message.model && modelName(message.model)];
  if (message.latency_ms !== null) {
    const first = message.first_text_ms;
    parts.push(
      seconds(message.latency_ms) + (first === null ? "" : ` (primeiro texto em ${seconds(first)})`),
    );
  }
  if (message.input_tokens !== null) {
    const output = message.output_tokens?.toLocaleString("pt-BR") ?? "?";
    parts.push(`${message.input_tokens.toLocaleString("pt-BR")} → ${output} tokens`);
  }
  parts.push(
    message.cost_usd === null
      ? "custo desconhecido"
      : `US$\u00a0${Number(message.cost_usd).toLocaleString("pt-BR", { maximumSignificantDigits: 3 })}`,
  );
  return parts.filter(Boolean).join(" · ");
}
