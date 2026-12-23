"use client";

import Link from "next/link";
import { type KeyboardEvent, type SubmitEvent, useEffect, useRef, useState } from "react";

import { Bubble, MessageBubble } from "@/components/chat/message-bubble";
import { MissingKeyNotice, SettingsLink } from "@/components/missing-key-notice";
import { Notice } from "@/components/notice";
import { Button, buttonVariants } from "@/components/ui/button";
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
import { cn } from "@/lib/utils";
import {
  type Conversation,
  getConversation,
  type Message,
  ProviderError,
  type ProviderErrorCode,
  sendMessage,
  startConversation,
} from "@/lib/chat";

const PROVIDER_ERRORS: Record<ProviderErrorCode, string> = {
  unreachable:
    "Não foi possível falar com o provedor de IA. Verifique a internet do servidor e tente de novo.",
  unavailable: "O provedor de IA está sobrecarregado. Tente de novo em instantes.",
  rejected: "O provedor de IA recusou o pedido. Verifique a chave e o saldo da conta.",
};

// The user fixes these in the settings
const KEY_PROBLEMS: Record<string, string> = {
  missing_provider_key: "Falta a sua chave do provedor deste modelo. Cadastre-a para conversar.",
  key_unreadable: "A sua chave deste provedor não pode mais ser lida. Cadastre-a de novo.",
};

function isKeyProblem(error: unknown): boolean {
  if (error instanceof ProviderError) return error.code === "rejected";
  return (codeOf(error) ?? "") in KEY_PROBLEMS;
}

function codeOf(error: unknown): string | undefined {
  return error instanceof ApiError ? (error.body as { code?: string } | null)?.code : undefined;
}

function describeError(error: unknown): string {
  if (error instanceof ProviderError) {
    return PROVIDER_ERRORS[error.code] ?? "O provedor de IA falhou. Tente de novo.";
  }
  if (error instanceof ApiError) {
    const code = codeOf(error);
    if (code && code in KEY_PROBLEMS) return KEY_PROBLEMS[code];
    if (code === "agent_archived") return "Este agente foi arquivado. Restaure-o para conversar.";
    if (code === "conversation_busy") {
      return "O agente ainda está terminando a resposta anterior.";
    }
    if (error.status === 401) return "Sua sessão terminou. Entre de novo para continuar.";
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
async function findSavedTurn(
  before: Conversation,
  question: string,
): Promise<Conversation | null> {
  for (let attempt = 0; attempt < 4; attempt++) {
    await wait(250);
    const now = await getConversation(before.id).catch(() => null);
    if (
      now &&
      now.messages.length > before.messages.length &&
      // The same conversation may be open in another tab, with other questions
      now.messages.at(-2)?.text === question
    ) {
      return now;
    }
  }
  return null;
}

/** The server returns only the saved answer: the question is the one we have just sent. */
function withTurn(conversation: Conversation, question: string, answer: Message): Conversation {
  const asked: Message = {
    id: `question-of-${answer.id}`,
    role: "user",
    text: question,
    created_at: answer.created_at,
    outcome: null,
    model: null,
    input_tokens: null,
    output_tokens: null,
    cost_usd: null,
    latency_ms: null,
    first_text_ms: null,
    sources: [],
  };
  return { ...conversation, messages: [...conversation.messages, asked, answer] };
}

type Props = {
  agent: Agent;
  title?: string;
  className?: string;
  /** A saved conversation to continue. Read only once: use a key to change it. */
  initial?: Conversation;
  /** Where a new conversation starts. Without it, it starts right here. */
  newConversationHref?: string;
  /** Called after each saved answer, and with null when the person starts over. */
  onConversation?: (conversation: Conversation | null) => void;
};

export function Chat({
  agent,
  title = "Testar agente",
  className,
  initial,
  newConversationHref,
  onConversation,
}: Props) {
  const [conversation, setConversation] = useState<Conversation | null>(initial ?? null);
  // The question and the pieces of the answer being written
  const [pending, setPending] = useState<{ question: string; answer: string } | null>(null);
  const [draft, setDraft] = useState("");
  const [error, setError] = useState<unknown>(null);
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

  function show(saved: Conversation) {
    setConversation(saved);
    onConversation?.(saved);
  }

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
      const answer = await sendMessage(current.id, question, {
        signal: controller.signal,
        onText: (piece) =>
          setPending((state) => state && { ...state, answer: state.answer + piece }),
      });
      show(withTurn(current, question, answer));
    } catch (caught) {
      // A refused request saved nothing. Any other failure may have left a part of the answer.
      const refused = caught instanceof ProviderError || caught instanceof ApiError;
      const saved = current && !refused ? await findSavedTurn(current, question) : null;
      if (saved) show(saved);
      // Give the question back, unless the person is already writing another one
      else setDraft((typed) => typed || question);
      if (!controller.signal.aborted) setError(caught);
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
    onConversation?.(null);
  }

  return (
    <Card className={cn("lg:sticky lg:top-8 lg:h-[calc(100dvh-4rem)]", className)}>
      <CardHeader>
        <CardTitle role="heading" aria-level={2}>
          {title}
        </CardTitle>
        <CardDescription>
          {conversation
            ? `Conversando com a versão ${conversation.agent_version}.`
            : "Usa a última versão salva."}
        </CardDescription>
        <CardAction>
          {newConversationHref ? (
            <Link href={newConversationHref} className={buttonVariants({ variant: "outline" })}>
              Nova conversa
            </Link>
          ) : (
            <Button
              variant="outline"
              onClick={startOver}
              disabled={conversation === null || pending !== null}
            >
              Nova conversa
            </Button>
          )}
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
              <Bubble role="assistant" text={pending.answer} writing />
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
        {error !== null && (
          <Notice>
            <p>{describeError(error)}</p>
            {isKeyProblem(error) && <SettingsLink />}
          </Notice>
        )}
        {error === null && !archived && (
          <MissingKeyNotice model={conversation?.model ?? version.config.model} />
        )}
        {outdated && (
          <p className="text-sm">
            O agente já está na versão {version.number}, e esta conversa continua na{" "}
            {conversation.agent_version}. Abra uma nova conversa para usar a atual.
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
