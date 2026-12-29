import { useState } from "react";

import { ConfirmDelete } from "@/components/agents/confirm-delete";
import { IntegrationForm } from "@/components/agents/integration-form";
import { ToolForm } from "@/components/agents/tool-form";
import { ToolItem } from "@/components/agents/tool-item";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { deleteIntegration, type Integration, type Tool } from "@/lib/tools";

type Props = {
  agentId: string;
  integration: Integration;
  tools: Tool[];
  onChanged: () => void;
};

function describeAuth({ auth_kind, token_last_four }: Integration): string {
  if (auth_kind === "none") return "sem autenticação";
  return token_last_four ? `token terminado em ${token_last_four}` : "token salvo";
}

export function IntegrationCard({ agentId, integration, tools, onChanged }: Props) {
  const [mode, setMode] = useState<"view" | "editing" | "deleting" | "adding">("view");
  const { name } = integration;
  const close = () => setMode("view");
  const saved = () => {
    close();
    onChanged();
  };

  return (
    <Card role="group" aria-label={name}>
      <CardHeader>
        <CardTitle role="heading" aria-level={2} className="break-words">
          {name}
        </CardTitle>
        <CardDescription className="break-all">
          {integration.base_url} · {describeAuth(integration)}
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        {mode === "editing" ? (
          <IntegrationForm
            agentId={agentId}
            integration={integration}
            onSaved={saved}
            onCancel={close}
          />
        ) : mode === "deleting" ? (
          <ConfirmDelete
            onConfirm={async () => {
              await deleteIntegration(agentId, integration.id);
              onChanged();
            }}
            onCancel={close}
          >
            Apagar esta API e o token dela?{" "}
            {tools.length > 0 &&
              (tools.length === 1
                ? "A ferramenta dela também será apagada. "
                : `As ${tools.length} ferramentas dela também serão apagadas. `)}
            Não dá para desfazer.
          </ConfirmDelete>
        ) : (
          <div className="flex gap-1">
            <Button
              variant="outline"
              size="sm"
              aria-label={`Editar a API ${name}`}
              onClick={() => setMode("editing")}
            >
              Editar API
            </Button>
            <Button
              variant="ghost"
              size="sm"
              aria-label={`Apagar a API ${name}`}
              onClick={() => setMode("deleting")}
            >
              Apagar
            </Button>
          </div>
        )}

        {tools.length > 0 && (
          <ul aria-label={`Ferramentas de ${name}`} className="divide-y rounded-xl border">
            {tools.map((tool) => (
              <ToolItem key={tool.id} agentId={agentId} tool={tool} onChanged={onChanged} />
            ))}
          </ul>
        )}
        {mode === "adding" ? (
          <div className="rounded-xl border p-3">
            <ToolForm
              agentId={agentId}
              integrationId={integration.id}
              onSaved={saved}
              onCancel={close}
            />
          </div>
        ) : (
          mode === "view" && (
            <>
              {tools.length === 0 && (
                <p className="text-sm">
                  Falta descrever o que o agente pode consultar aqui. Sem uma ferramenta, ele não
                  usa esta API.
                </p>
              )}
              <Button
                variant={tools.length === 0 ? "default" : "outline"}
                aria-label={`Adicionar ferramenta em ${name}`}
                onClick={() => setMode("adding")}
              >
                Adicionar ferramenta
              </Button>
            </>
          )
        )}
      </CardContent>
    </Card>
  );
}
