"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { AgentAvatar } from "@/components/agents/agent-avatar";
import { AgentDocuments } from "@/components/agents/agent-documents";
import { AgentForm } from "@/components/agents/agent-form";
import { AgentTools } from "@/components/agents/agent-tools";
import { VersionHistory } from "@/components/agents/version-history";
import { Chat } from "@/components/chat/chat";
import { Notice } from "@/components/notice";
import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import {
  type Agent,
  type AgentDraft,
  type AgentVersion,
  getAgent,
  toDraft,
  updateAgent,
} from "@/lib/agents";
import { ApiError } from "@/lib/api";
import { cn } from "@/lib/utils";

type State =
  | { kind: "loading" }
  // load identifies each download, to build a new form when the data comes again
  | { kind: "loaded"; agent: Agent; load: number }
  | { kind: "missing" }
  | { kind: "failed" };

const TABS = [
  { id: "config", label: "Configuração" },
  { id: "documents", label: "Documentos" },
  { id: "tools", label: "Ferramentas" },
  { id: "versions", label: "Versões" },
  // On large screens the chat is always beside the other tabs
  { id: "chat", label: "Testar", className: "lg:hidden" },
] as const;

let loads = 0;

export function AgentEditor({ id }: { id: string }) {
  const [state, setState] = useState<State>({ kind: "loading" });
  const [attempt, setAttempt] = useState(0);
  const [unsaved, setUnsaved] = useState(false);
  const [tab, setTab] = useState<(typeof TABS)[number]["id"]>("config");
  const [documentsOpened, setDocumentsOpened] = useState(false);
  const [toolsOpened, setToolsOpened] = useState(false);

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

  /** The old configuration becomes a new version, so nothing leaves the history. */
  async function restore(version: AgentVersion): Promise<number> {
    const draft = { name: agent.name, ...version.config };
    const updated = await updateAgent(id, draft, agent.current_version.number);
    setState({ kind: "loaded", agent: updated, load: ++loads });
    return updated.current_version.number;
  }

  // The form and the chat stay on the screen while the other version loads
  const refresh = () => setAttempt((current) => current + 1);

  return (
    <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)]">
      <div className="min-w-0 space-y-6">
        <header className="flex items-center gap-3">
          <AgentAvatar name={agent.name} />
          <div className="min-w-0 flex-1 space-y-1">
            <h1 className="text-2xl font-semibold tracking-tight break-words">{agent.name}</h1>
            <div className="flex gap-2">
              <Badge variant="outline">versão {agent.current_version.number}</Badge>
              {agent.archived_at && <Badge variant="secondary">arquivado</Badge>}
            </div>
          </div>
          <Link href={`/agents/${id}/chat`} className={buttonVariants({ variant: "outline" })}>
            Conversas
          </Link>
        </header>
        <div role="group" aria-label="Seções do agente" className="flex flex-wrap gap-x-5 border-b">
          {TABS.map(({ id, label, ...rest }) => (
            <button
              key={id}
              type="button"
              aria-pressed={tab === id}
              onClick={() => {
                setTab(id);
                if (id === "documents") setDocumentsOpened(true);
                if (id === "tools") setToolsOpened(true);
              }}
              className={cn(
                "-mb-px rounded-t border-b-2 pb-2 text-sm outline-none focus-visible:ring-3 focus-visible:ring-ring/50",
                tab === id
                  ? "border-primary font-medium text-primary"
                  : "border-transparent text-muted-foreground hover:text-foreground",
                "className" in rest && rest.className,
              )}
            >
              {label}
            </button>
          ))}
        </div>
        {tab === "versions" && (
          <VersionHistory
            agent={agent}
            unsaved={unsaved}
            onRestore={restore}
            onConflict={refresh}
          />
        )}
        {/* Loaded when first opened. Then only hidden, so an upload goes on in another tab */}
        {documentsOpened && (
          <div className={cn(tab !== "documents" && "hidden")}>
            <AgentDocuments agentId={id} />
          </div>
        )}
        {toolsOpened && (
          <div className={cn(tab !== "tools" && "hidden")}>
            <AgentTools agentId={id} />
          </div>
        )}
        {/* Hidden, not removed: what was typed and the conversation must survive the tabs */}
        <div className={cn(tab !== "config" && "hidden", tab === "chat" && "lg:block")}>
          <AgentForm
            key={load}
            initial={toDraft(agent)}
            submitLabel="Salvar alterações"
            onSave={save}
            onReload={refresh}
            onChanged={setUnsaved}
          />
        </div>
      </div>
      <div className={cn("min-w-0 lg:block lg:self-stretch", tab !== "chat" && "hidden")}>
        <Chat agent={agent} />
      </div>
    </div>
  );
}
