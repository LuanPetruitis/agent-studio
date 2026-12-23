"use client";

import { ArrowLeftIcon } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { Chat } from "@/components/chat/chat";
import { ConversationLinks } from "@/components/conversations/conversation-links";
import { useConversations } from "@/components/conversations/use-conversations";
import { Notice } from "@/components/notice";
import { Button, buttonVariants } from "@/components/ui/button";
import { type Agent, getAgent } from "@/lib/agents";
import { ApiError } from "@/lib/api";
import { type Conversation, getConversation } from "@/lib/chat";

/** Continue a saved conversation, or start one with an agent. */
type Target = { conversationId: string } | { agentId: string };

type State =
  | { kind: "loading" }
  | { kind: "loaded"; agent: Agent; conversation?: Conversation }
  | { kind: "missing" }
  | { kind: "failed" };

export function NewConversationScreen({ agentId }: { agentId: string }) {
  // Next.js keeps the page alive after the person leaves. This id changes when a link opens the
  // page again, which must be a new conversation, but not when the back button does.
  const { bfcacheId } = useRouter();
  return <ConversationScreen key={bfcacheId} target={{ agentId }} />;
}

export function ConversationScreen({ target }: { target: Target }) {
  const [state, setState] = useState<State>({ kind: "loading" });
  const [attempt, setAttempt] = useState(0);
  const conversationId = "conversationId" in target ? target.conversationId : null;
  const agentId = "agentId" in target ? target.agentId : null;

  useEffect(() => {
    const controller = new AbortController();

    async function load() {
      const conversation =
        conversationId === null
          ? undefined
          : await getConversation(conversationId, controller.signal);
      const agent = await getAgent(conversation?.agent_id ?? agentId!, controller.signal);
      setState({ kind: "loaded", agent, conversation });
    }

    load().catch((error) => {
      if (controller.signal.aborted) return;
      const missing = error instanceof ApiError && [404, 422].includes(error.status);
      setState({ kind: missing ? "missing" : "failed" });
    });

    return () => controller.abort();
  }, [conversationId, agentId, attempt]);

  function tryAgain() {
    setState({ kind: "loading" });
    setAttempt((current) => current + 1);
  }

  return (
    <div className="space-y-4">
      <Link
        href="/conversations"
        className="flex w-fit items-center gap-1 text-sm text-muted-foreground hover:text-foreground"
      >
        <ArrowLeftIcon className="size-4" aria-hidden />
        Todas as conversas
      </Link>
      {state.kind === "loading" && <p className="text-muted-foreground">Carregando conversa…</p>}
      {state.kind === "missing" && <Notice>Conversa não encontrada.</Notice>}
      {state.kind === "failed" && (
        <Notice>
          <p>Não foi possível carregar a conversa.</p>
          <Button variant="outline" className="w-fit" onClick={tryAgain}>
            Tentar de novo
          </Button>
        </Notice>
      )}
      {state.kind === "loaded" && (
        <Loaded agent={state.agent} conversation={state.conversation} />
      )}
    </div>
  );
}

function Loaded({ agent, conversation }: { agent: Agent; conversation?: Conversation }) {
  const { conversations, refresh } = useConversations(agent.id);
  const [currentId, setCurrentId] = useState(conversation?.id);

  return (
    <div className="grid items-start gap-6 lg:grid-cols-[16rem_minmax(0,1fr)]">
      {/* After the chat on small screens, where the person came to talk */}
      <aside
        aria-label={`Conversas com ${agent.name}`}
        className="order-last min-w-0 space-y-3 lg:sticky lg:top-8 lg:order-first lg:max-h-[calc(100dvh-7rem)] lg:overflow-y-auto"
      >
        <div className="flex items-center justify-between gap-2 px-3">
          <h2 className="truncate font-medium">Com {agent.name}</h2>
          <Link href={`/agents/${agent.id}`} className={buttonVariants({ variant: "link", size: "sm" })}>
            Editar
          </Link>
        </div>
        {conversations === null && (
          <p className="px-3 text-sm text-muted-foreground">Carregando…</p>
        )}
        {conversations === "failed" && (
          <Notice>
            <p>Não foi possível carregar as conversas anteriores.</p>
            <Button variant="outline" className="w-fit" onClick={refresh}>
              Tentar de novo
            </Button>
          </Notice>
        )}
        {Array.isArray(conversations) &&
          (conversations.length === 0 ? (
            <p className="px-3 text-sm text-muted-foreground">Esta será a primeira conversa.</p>
          ) : (
            <ConversationLinks conversations={conversations} currentId={currentId} />
          ))}
      </aside>
      <h1 className="sr-only">Conversa com {agent.name}</h1>
      <Chat
        agent={agent}
        title={agent.name}
        // Leaves room for the link above
        className="lg:h-[calc(100dvh-6.25rem)]"
        initial={conversation}
        newConversationHref={conversation ? `/agents/${agent.id}/chat` : undefined}
        onConversation={(saved) => {
          setCurrentId(saved?.id);
          refresh();
        }}
      />
    </div>
  );
}
