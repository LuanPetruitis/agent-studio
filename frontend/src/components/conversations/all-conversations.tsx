"use client";

import Link from "next/link";
import { useEffect, useId, useState } from "react";

import { ConversationLinks } from "@/components/conversations/conversation-links";
import { useConversations } from "@/components/conversations/use-conversations";
import { Notice } from "@/components/notice";
import { Button, buttonVariants } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { type AgentSummary, listAgents } from "@/lib/agents";

export function AllConversations() {
  const [agentId, setAgentId] = useState<string | null>(null);
  const [agents, setAgents] = useState<AgentSummary[]>([]);
  const { conversations, refresh } = useConversations(agentId);
  const selectId = useId();

  useEffect(() => {
    const controller = new AbortController();
    Promise.all([listAgents(false, controller.signal), listAgents(true, controller.signal)])
      .then(([active, archived]) => setAgents([...active, ...archived]))
      // Without the filter, the page is still useful: the list shows its own error
      .catch(() => {});
    return () => controller.abort();
  }, []);

  const agent = agents.find(({ id }) => id === agentId);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end gap-3">
        <div className="min-w-48 flex-1 space-y-1.5 sm:flex-none">
          <Label htmlFor={selectId}>Agente</Label>
          <NativeSelect
            id={selectId}
            className="w-full"
            value={agentId ?? ""}
            onChange={(event) => setAgentId(event.target.value || null)}
          >
            <NativeSelectOption value="">Todos os agentes</NativeSelectOption>
            {agents.map(({ id, name, archived_at }) => (
              <NativeSelectOption key={id} value={id}>
                {name}
                {archived_at && " (arquivado)"}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </div>
        {agent && !agent.archived_at && (
          <Link href={`/agents/${agent.id}/chat`} className={buttonVariants()}>
            Nova conversa
          </Link>
        )}
      </div>

      {conversations === null && <p className="text-muted-foreground">Carregando conversas…</p>}
      {conversations === "failed" && (
        <Notice>
          <p>Não foi possível carregar as conversas.</p>
          <Button variant="outline" className="w-fit" onClick={refresh}>
            Tentar de novo
          </Button>
        </Notice>
      )}
      {Array.isArray(conversations) && conversations.length === 0 && (
        <p className="rounded-xl border border-dashed p-8 text-center text-muted-foreground">
          Nenhuma conversa ainda.{" "}
          <Link href="/" className="text-foreground underline underline-offset-4">
            Escolha um agente
          </Link>{" "}
          para começar.
        </p>
      )}
      {Array.isArray(conversations) && conversations.length > 0 && (
        <div className="rounded-xl border bg-card p-2">
          <ConversationLinks conversations={conversations} showAgent={agentId === null} />
        </div>
      )}
    </div>
  );
}
