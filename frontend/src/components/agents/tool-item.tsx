import { useState } from "react";

import { ConfirmDelete } from "@/components/agents/confirm-delete";
import { ToolForm } from "@/components/agents/tool-form";
import { ToolTester } from "@/components/agents/tool-tester";
import { Notice } from "@/components/notice";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { deleteTool, describeToolError, setEnabled, type Tool } from "@/lib/tools";

type Props = { agentId: string; tool: Tool; onChanged: () => void };

export function ToolItem({ agentId, tool, onChanged }: Props) {
  const [mode, setMode] = useState<"view" | "testing" | "editing" | "deleting">("view");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const close = () => setMode("view");

  async function toggle() {
    setBusy(true);
    setError(null);
    try {
      await setEnabled(agentId, tool, !tool.enabled);
      onChanged();
    } catch (caught) {
      setError(describeToolError(caught));
    } finally {
      setBusy(false);
    }
  }

  if (mode === "editing") {
    return (
      <li className="p-3">
        <ToolForm
          agentId={agentId}
          integrationId={tool.integration_id}
          tool={tool}
          onSaved={() => {
            close();
            onChanged();
          }}
          onCancel={close}
        />
      </li>
    );
  }

  return (
    <li className="space-y-3 p-3 text-sm">
      <div className="flex flex-wrap items-center gap-2">
        <p className="font-mono font-medium break-all">{tool.name}</p>
        {!tool.enabled && <Badge variant="secondary">desativada</Badge>}
      </div>
      <p className="break-words whitespace-pre-wrap">{tool.description}</p>
      <p className="font-mono text-xs break-all text-muted-foreground">
        {tool.method} {tool.path}
      </p>
      <div className="flex flex-wrap gap-1">
        <Button
          variant="outline"
          size="sm"
          aria-expanded={mode === "testing"}
          aria-label={`${mode === "testing" ? "Fechar teste de" : "Testar"} ${tool.name}`}
          onClick={() => setMode(mode === "testing" ? "view" : "testing")}
        >
          {mode === "testing" ? "Fechar teste" : "Testar"}
        </Button>
        <Button
          variant="ghost"
          size="sm"
          aria-label={`Editar ${tool.name}`}
          onClick={() => setMode("editing")}
        >
          Editar
        </Button>
        <Button
          variant="ghost"
          size="sm"
          disabled={busy}
          aria-label={`${tool.enabled ? "Desativar" : "Ativar"} ${tool.name}`}
          onClick={toggle}
        >
          {tool.enabled ? "Desativar" : "Ativar"}
        </Button>
        <Button
          variant="ghost"
          size="sm"
          aria-label={`Apagar ${tool.name}`}
          onClick={() => setMode("deleting")}
        >
          Apagar
        </Button>
      </div>
      {error && <Notice>{error}</Notice>}
      {mode === "testing" && <ToolTester agentId={agentId} tool={tool} />}
      {mode === "deleting" && (
        <ConfirmDelete
          onConfirm={async () => {
            await deleteTool(agentId, tool.id);
            onChanged();
          }}
          onCancel={close}
        >
          Apagar esta ferramenta? O agente deixa de usá-la. Para uma pausa, prefira desativar.
        </ConfirmDelete>
      )}
    </li>
  );
}
