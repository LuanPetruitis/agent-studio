import { useRef } from "react";

import { ModelText, OpenSourceContext } from "@/components/chat/markdown";
import { SourceList } from "@/components/chat/source-list";
import { modelName } from "@/lib/agents";
import type { Message, Source } from "@/lib/chat";
import { hideUnfinishedCitation } from "@/lib/citations";
import { cn } from "@/lib/utils";

/** The agent writes Markdown. What the person wrote is shown exactly as it is. */
export function Bubble({
  role,
  text,
  sources,
  writing = false,
}: {
  role: Message["role"];
  text: string;
  sources?: Source[];
  /** The answer is not finished: its sources are still unknown. */
  writing?: boolean;
}) {
  return (
    <div
      className={cn(
        "w-fit max-w-[85%] rounded-2xl px-3.5 py-2 text-sm leading-relaxed break-words",
        role === "user"
          ? "ml-auto rounded-br-md bg-primary whitespace-pre-wrap text-primary-foreground"
          : "rounded-bl-md bg-muted",
      )}
    >
      {role === "user" ? (
        text
      ) : (
        <ModelText
          text={writing ? hideUnfinishedCitation(text) : text}
          sources={writing ? [] : sources}
        />
      )}
    </div>
  );
}

const OUTCOMES: Partial<Record<NonNullable<Message["outcome"]>, string>> = {
  truncated: "Resposta cortada pelo limite de tokens.",
  refused: "O modelo se recusou a responder.",
  stopped: "Resposta interrompida.",
};

export function MessageBubble({ message }: { message: Message }) {
  const outcome = message.outcome && OUTCOMES[message.outcome];
  const sourcesRef = useRef<HTMLOListElement>(null);

  function openSource(shown: number) {
    const details = sourcesRef.current?.querySelectorAll("details")[shown - 1];
    if (!details) return;
    details.open = true;
    // Also brings it into view, and the keyboard goes on from there
    details.querySelector("summary")?.focus();
  }

  return (
    <div className="space-y-1">
      {message.text && (
        <OpenSourceContext value={openSource}>
          <Bubble
            role={message.role}
            text={message.text}
            sources={message.sources.length > 0 ? message.sources : undefined}
          />
        </OpenSourceContext>
      )}
      <SourceList ref={sourcesRef} sources={message.sources} />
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
