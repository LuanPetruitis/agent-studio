"use client";

import { useEffect, useState } from "react";

import { Notice } from "@/components/notice";
import { KeyCard } from "@/components/settings/key-card";
import { Button } from "@/components/ui/button";
import { listKeys, PROVIDERS, type ProviderKey } from "@/lib/provider-keys";

type State =
  | { kind: "loading" }
  | { kind: "loaded"; keys: ProviderKey[] }
  | { kind: "failed" };

export function ProviderKeys() {
  const [state, setState] = useState<State>({ kind: "loading" });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    listKeys(controller.signal)
      .then((keys) => setState({ kind: "loaded", keys }))
      .catch(() => {
        if (!controller.signal.aborted) setState({ kind: "failed" });
      });
    return () => controller.abort();
  }, [attempt]);

  return (
    <section aria-labelledby="providers-title" className="space-y-4">
      <div className="space-y-1">
        <h2 id="providers-title" className="text-lg font-medium">
          Provedores de IA
        </h2>
        <p className="text-sm text-muted-foreground">
          Cadastre a sua própria chave de cada provedor. Ela é guardada criptografada e não aparece
          de novo, só os 4 últimos caracteres.
        </p>
        <p className="text-sm text-muted-foreground">
          Cada agente usa a chave do provedor do modelo dele, e o gasto vai para a sua conta nesse
          provedor.
        </p>
      </div>

      {state.kind === "loading" && <p className="text-muted-foreground">Carregando chaves…</p>}

      {state.kind === "failed" && (
        <Notice>
          <p>Não foi possível carregar as suas chaves.</p>
          <Button
            variant="outline"
            className="w-fit"
            onClick={() => {
              setState({ kind: "loading" });
              setAttempt((current) => current + 1);
            }}
          >
            Tentar de novo
          </Button>
        </Notice>
      )}

      {state.kind === "loaded" &&
        PROVIDERS.map((provider) => (
          <KeyCard
            key={provider.id}
            provider={provider}
            initial={state.keys.find((saved) => saved.provider === provider.id) ?? null}
          />
        ))}
    </section>
  );
}
