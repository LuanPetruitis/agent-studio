"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { AgentForm } from "@/components/agents/agent-form";
import { Chat } from "@/components/chat/chat";
import { Notice } from "@/components/notice";
import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import { type Agent, type AgentDraft, getAgent, toDraft, updateAgent } from "@/lib/agents";
import { ApiError } from "@/lib/api";

type State =
  | { kind: "loading" }
  // load identifies each download, to build a new form when the data comes again
  | { kind: "loaded"; agent: Agent; load: number }
  | { kind: "missing" }
  | { kind: "failed" };

let loads = 0;

export function AgentEditor({ id }: { id: string }) {
  const [state, setState] = useState<State>({ kind: "loading" });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();

    getAgent(id, controller.signal)
      .then((agent) => setState({ kind: "loaded", agent, load: ++loads }))
      .catch((error) => {
        if (controller.signal.aborted) return;
        // 422: the address does not even have the format of an id
        const missing = error instanceof ApiError && [404, 422].includes(error.status);
        setState({ kind: missing ? "missing" : "failed" });
      });

    return () => controller.abort();
  }, [id, attempt]);

  function reload() {
    setState({ kind: "loading" });
    setAttempt((current) => current + 1);
  }

  if (state.kind === "loading") return <p className="text-muted-foreground">Carregando agente…</p>;

  if (state.kind === "missing") {
    return (
      <Notice>
        <p>Agente não encontrado.</p>
        <Link href="/" className={buttonVariants({ variant: "outline", className: "w-fit" })}>
          Ver todos os agentes
        </Link>
      </Notice>
    );
  }

  if (state.kind === "failed") {
    return (
      <Notice>
        <p>Não foi possível carregar o agente.</p>
        <Button variant="outline" className="w-fit" onClick={reload}>
          Tentar de novo
        </Button>
      </Notice>
    );
  }

  const { agent, load } = state;

  async function save(draft: AgentDraft, overwriteVersion?: number): Promise<AgentDraft> {
    const updated = await updateAgent(
      id,
      draft,
      overwriteVersion ?? agent.current_version.number,
    );
    setState({ kind: "loaded", agent: updated, load });
    return toDraft(updated);
  }

  return (
    <div className="grid items-start gap-8 lg:grid-cols-2">
      <div className="min-w-0 space-y-6">
        <header className="space-y-2">
          <h1 className="text-2xl font-semibold tracking-tight break-words">{agent.name}</h1>
          <div className="flex gap-2">
            <Badge variant="outline">versão {agent.current_version.number}</Badge>
            {agent.archived_at && <Badge variant="secondary">arquivado</Badge>}
          </div>
        </header>
        <AgentForm
          key={load}
          initial={toDraft(agent)}
          submitLabel="Salvar alterações"
          onSave={save}
          // The chat stays on the screen while the other version loads
          onReload={() => setAttempt((current) => current + 1)}
        />
      </div>
      <Chat agent={agent} />
    </div>
  );
}
