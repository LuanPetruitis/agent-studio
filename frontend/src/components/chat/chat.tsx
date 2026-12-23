"use client";

import { type KeyboardEvent, type SubmitEvent, useEffect, useRef, useState } from "react";

import { Bubble, MessageBubble } from "@/components/chat/message-bubble";
import { Notice } from "@/components/notice";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardAction,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Textarea } from "@/components/ui/textarea";
import type { Agent } from "@/lib/agents";
import { ApiError } from "@/lib/api";
import {
  type Conversation,
  getConversation,
  ProviderError,
  type ProviderErrorCode,
  sendMessage,
  startConversation,
} from "@/lib/chat";

const PROVIDER_ERRORS: Record<ProviderErrorCode, string> = {
  not_configured: "Falta configurar a chave do provedor de IA (ANTHROPIC_API_KEY).",
  unreachable:
    "Não foi possível falar com o provedor de IA. Verifique a internet do servidor e tente de novo.",
  unavailable: "O provedor de IA está sobrecarregado. Tente de novo em instantes.",
  rejected: "O provedor de IA recusou o pedido. Verifique a chave e o saldo da conta.",
};

function describeError(error: unknown): string {
  if (error instanceof ProviderError) {
    return PROVIDER_ERRORS[error.code] ?? "O provedor de IA falhou. Tente de novo.";
  }
  if (error instanceof ApiError) {
    if (error.status === 409) return "O agente ainda está terminando a resposta anterior.";
    if (error.status === 422) return "Mensagem inválida: use no máximo 10.000 caracteres.";
    return "A API recusou a mensagem. Tente de novo.";
  }
  return "A conexão caiu. Tente de novo.";
}

const wait = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

/**
 * After an interruption only the server knows what was saved, and it needs a moment to notice
 * that we left. Returns null if nothing was saved.
 */
async function findSavedTurn(before: Conversation): Promise<Conversation | null> {
  for (let attempt = 0; attempt < 4; attempt++) {
    await wait(250);
    const now = await getConversation(before.id).catch(() => null);
    if (now && now.messages.length > before.messages.length) return now;
  }
  return null;
}

export function Chat({ agent }: { agent: Agent }) {
  const [conversation, setConversation] = useState<Conversation | null>(null);
  // The question and the pieces of the answer being written
  const [pending, setPending] = useState<{ question: string; answer: string } | null>(null);
  const [draft, setDraft] = useState("");
  const [error, setError] = useState<string | null>(null);
  const controllerRef = useRef<AbortController | null>(null);
  const logRef = useRef<HTMLDivElement>(null);
  const followRef = useRef(true);

  // Leaving the page stops the model
  useEffect(() => () => controllerRef.current?.abort(), []);

  // Follow the answer, unless the person scrolled up to read something
  useEffect(() => {
    const log = logRef.current;
    if (log && followRef.current) log.scrollTop = log.scrollHeight;
  }, [conversation, pending]);

  const version = agent.current_version;
  const outdated = conversation !== null && conversation.agent_version !== version.number;
  const welcome = conversation ? conversation.welcome_message : version.config.welcome_message;
  const archived = agent.archived_at !== null;
  const canSend = pending === null && !archived && draft.trim() !== "";

  async function send() {
    if (!canSend) return;
    const question = draft;
    const controller = new AbortController();
    controllerRef.current = controller;
    followRef.current = true;
    setDraft("");
    setError(null);
    setPending({ question, answer: "" });

    let current = conversation;
    try {
      // Created only now, so opening the page does not leave empty conversations behind
      current ??= await startConversation(agent.id);
      setConversation(current);
      controller.signal.throwIfAborted();
      await sendMessage(current.id, question, {
        signal: controller.signal,
        onText: (piece) =>
          setPending((state) => state && { ...state, answer: state.answer + piece }),
      });
      setConversation(await getConversation(current.id));
    } catch (caught) {
      // A refused request saved nothing. Any other failure may have left a part of the answer.
      const refused = caught instanceof ProviderError || caught instanceof ApiError;
      const saved = current && !refused ? await findSavedTurn(current) : null;
      if (saved) setConversation(saved);
      // Give the question back, unless the person is already writing another one
      else setDraft((typed) => typed || question);
      if (!controller.signal.aborted) setError(describeError(caught));
    } finally {
      setPending(null);
    }
  }

  function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    void send();
  }

  function onKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    // isComposing: this Enter only confirms an accent or a character
    if (event.key !== "Enter" || event.shiftKey || event.nativeEvent.isComposing) return;
    event.preventDefault();
    void send();
  }

  function startOver() {
    setConversation(null);
    setError(null);
  }

  return (
    <Card className="lg:sticky lg:top-8 lg:h-[calc(100dvh-4rem)]">
      <CardHeader>
        <CardTitle role="heading" aria-level={2}>
          Testar agente
        </CardTitle>
        <CardDescription>
          {conversation
            ? `Conversando com a versão ${conversation.agent_version}.`
            : "Usa a última versão salva."}
        </CardDescription>
        <CardAction>
          <Button
            variant="outline"
            onClick={startOver}
            disabled={conversation === null || pending !== null}
          >
            Nova conversa
          </Button>
        </CardAction>
      </CardHeader>

      <CardContent
        ref={logRef}
        role="region"
        aria-label="Conversa"
        tabIndex={0}
        className="h-96 min-h-0 flex-1 space-y-4 overflow-y-auto lg:h-auto"
        onScroll={({ currentTarget: log }) => {
          followRef.current = log.scrollHeight - log.scrollTop - log.clientHeight < 40;
        }}
      >
        {welcome && <Bubble role="assistant" text={welcome} />}
        {conversation?.messages.map((message) => (
          <MessageBubble key={message.id} message={message} />
        ))}
        {pending && (
          <>
            <Bubble role="user" text={pending.question} />
            {pending.answer ? (
              <Bubble role="assistant" text={pending.answer} />
            ) : (
              <p className="animate-pulse text-sm text-muted-foreground">Pensando…</p>
            )}
          </>
        )}
      </CardContent>
      {/* One short announcement: reading each piece aloud would be unbearable */}
      <p role="status" className="sr-only">
        {pending ? "O agente está respondendo." : conversation?.messages.length ? "Resposta pronta." : ""}
      </p>

      <CardFooter className="flex-col items-stretch gap-3">
        {error && <Notice>{error}</Notice>}
        {outdated && (
          <p className="text-sm">
            Você salvou a versão {version.number}. Abra uma nova conversa para testá-la.
          </p>
        )}
        {archived && <p className="text-sm">Restaure o agente para conversar com ele.</p>}
        <form onSubmit={submit} className="flex items-end gap-2">
          <Textarea
            aria-label="Mensagem"
            placeholder="Escreva uma mensagem"
            className="max-h-40 min-h-9 bg-background"
            rows={1}
            value={draft}
            disabled={archived}
            onChange={(event) => setDraft(event.target.value)}
            onKeyDown={onKeyDown}
          />
          {pending ? (
            <Button
              key="stop"
              type="button"
              variant="outline"
              size="lg"
              onClick={() => controllerRef.current?.abort()}
            >
              Parar
            </Button>
          ) : (
            <Button key="send" type="submit" size="lg" disabled={!canSend}>
              Enviar
            </Button>
          )}
        </form>
      </CardFooter>
    </Card>
  );
}
