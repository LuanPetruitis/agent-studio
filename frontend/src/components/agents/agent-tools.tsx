"use client";

import { useState } from "react";

import { IntegrationCard } from "@/components/agents/integration-card";
import { IntegrationForm } from "@/components/agents/integration-form";
import { useTools } from "@/components/agents/use-tools";
import { Notice } from "@/components/notice";
import { Button } from "@/components/ui/button";

/** The APIs that the agent can consult, each one with its tools. */
export function AgentTools({ agentId }: { agentId: string }) {
  const { data, failed, refresh } = useTools(agentId);
  const [adding, setAdding] = useState(false);

  return (
    <section aria-label="Ferramentas" className="space-y-4">
      <p className="text-sm text-muted-foreground">
        Com uma ferramenta, o agente consulta uma API durante a conversa. Ele escolhe quando usar e
        preenche os parâmetros, mas nunca vê o endereço nem o token. Por enquanto, só consultas
        (GET). As mudanças valem na hora, em todas as versões e conversas dele.
      </p>

      {failed && (
        <Notice>
          <p>
            {data
              ? "Não foi possível atualizar a lista. O que está na tela pode estar desatualizado."
              : "Não foi possível carregar as ferramentas."}
          </p>
          <Button variant="outline" className="w-fit" onClick={refresh}>
            Tentar de novo
          </Button>
        </Notice>
      )}
      {!data && !failed && <p className="text-muted-foreground">Carregando ferramentas…</p>}

      {data?.integrations.length === 0 && !adding && (
        <p className="text-sm">
          Nenhuma API ainda. Comece cadastrando o endereço e o token dela. Depois, descreva cada
          consulta que o agente pode fazer.
        </p>
      )}
      {data?.integrations.map((integration) => (
        <IntegrationCard
          key={integration.id}
          agentId={agentId}
          integration={integration}
          tools={data.tools.filter((tool) => tool.integration_id === integration.id)}
          onChanged={refresh}
        />
      ))}

      {data &&
        (adding ? (
          <div className="rounded-xl border p-4">
            <IntegrationForm
              agentId={agentId}
              onSaved={() => {
                setAdding(false);
                refresh();
              }}
              onCancel={() => setAdding(false)}
            />
          </div>
        ) : (
          <Button
            variant={data.integrations.length === 0 ? "default" : "outline"}
            onClick={() => setAdding(true)}
          >
            {data.integrations.length === 0 ? "Cadastrar API" : "Cadastrar outra API"}
          </Button>
        ))}
    </section>
  );
}
