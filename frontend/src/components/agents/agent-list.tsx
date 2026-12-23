"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { AgentAvatar } from "@/components/agents/agent-avatar";
import { Notice } from "@/components/notice";
import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import { type AgentSummary, listAgents, modelName, setAgentArchived } from "@/lib/agents";

type State =
  | { kind: "loading" }
  | { kind: "loaded"; agents: AgentSummary[] }
  | { kind: "failed" };

export function AgentList() {
  const [archived, setArchived] = useState(false);
  const [state, setState] = useState<State>({ kind: "loading" });
  const [attempt, setAttempt] = useState(0);
  const [movingId, setMovingId] = useState<string | null>(null);
  const [moveFailed, setMoveFailed] = useState(false);

  useEffect(() => {
    const controller = new AbortController();

    listAgents(archived, controller.signal)
      .then((agents) => setState({ kind: "loaded", agents }))
      .catch(() => {
        // Aborted by the cleanup below: a newer request owns the state
        if (!controller.signal.aborted) setState({ kind: "failed" });
      });

    return () => controller.abort();
  }, [archived, attempt]);

  function show(nextArchived: boolean) {
    if (nextArchived === archived) return;
    setArchived(nextArchived);
    setState({ kind: "loading" });
    setMoveFailed(false);
  }

  function tryAgain() {
    setState({ kind: "loading" });
    setAttempt((current) => current + 1);
  }

  async function move(agent: AgentSummary) {
    setMovingId(agent.id);
    setMoveFailed(false);
    try {
      await setAgentArchived(agent.id, agent.archived_at === null);
      setAttempt((current) => current + 1);
    } catch {
      setMoveFailed(true);
    } finally {
      setMovingId(null);
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex gap-1" role="group" aria-label="Filtrar agentes">
        <Button
          variant={archived ? "ghost" : "secondary"}
          aria-pressed={!archived}
          onClick={() => show(false)}
        >
          Ativos
        </Button>
        <Button
          variant={archived ? "secondary" : "ghost"}
          aria-pressed={archived}
          onClick={() => show(true)}
        >
          Arquivados
        </Button>
      </div>

      {moveFailed && <Notice>Não foi possível mover o agente. Tente de novo.</Notice>}

      {state.kind === "loading" && <p className="text-muted-foreground">Carregando agentes…</p>}

      {state.kind === "failed" && (
        <Notice>
          <p>Não foi possível carregar os agentes.</p>
          <div className="flex gap-2">
            <Button variant="outline" onClick={tryAgain}>
              Tentar de novo
            </Button>
            <Link href="/status" className={buttonVariants({ variant: "link" })}>
              Ver status do sistema
            </Link>
          </div>
        </Notice>
      )}

      {state.kind === "loaded" && state.agents.length === 0 && (
        <div className="rounded-xl border border-dashed p-8 text-center text-muted-foreground">
          {archived ? (
            <p>Nenhum agente arquivado.</p>
          ) : (
            <p>
              Nenhum agente ativo.{" "}
              <Link href="/agents/new" className="text-foreground underline underline-offset-4">
                Crie um
              </Link>
              .
            </p>
          )}
        </div>
      )}

      {state.kind === "loaded" && state.agents.length > 0 && (
        <ul className="grid gap-3 sm:grid-cols-2">
          {state.agents.map((agent) => (
            <li
              key={agent.id}
              className="flex items-center gap-3 rounded-xl border bg-card p-4 transition-colors hover:border-ring"
            >
              <AgentAvatar name={agent.name} />
              <div className="min-w-0 flex-1 space-y-1">
                <Link
                  href={`/agents/${agent.id}`}
                  className="block truncate font-medium underline-offset-4 hover:underline"
                >
                  {agent.name}
                </Link>
                <div className="flex flex-wrap gap-2">
                  <Badge variant="secondary">{modelName(agent.model)}</Badge>
                  <Badge variant="outline">versão {agent.version}</Badge>
                </div>
              </div>
              {!agent.archived_at && (
                <Link
                  href={`/agents/${agent.id}/chat`}
                  aria-label={`Conversar com ${agent.name}`}
                  className={buttonVariants({ variant: "outline" })}
                >
                  Conversar
                </Link>
              )}
              <Button
                variant="ghost"
                disabled={movingId !== null}
                aria-label={`${agent.archived_at ? "Restaurar" : "Arquivar"} ${agent.name}`}
                onClick={() => move(agent)}
              >
                {agent.archived_at ? "Restaurar" : "Arquivar"}
              </Button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
