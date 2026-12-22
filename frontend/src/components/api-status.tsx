"use client";

import { useEffect, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { getHealth, type Health } from "@/lib/api";

type State =
  | { kind: "loading" }
  | { kind: "loaded"; health: Health }
  | { kind: "unreachable" };

export function ApiStatus() {
  const [state, setState] = useState<State>({ kind: "loading" });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();

    getHealth(controller.signal)
      .then((health) => setState({ kind: "loaded", health }))
      .catch(() => {
        // Aborted by the cleanup below: a newer request owns the state
        if (!controller.signal.aborted) setState({ kind: "unreachable" });
      });

    return () => controller.abort();
  }, [attempt]);

  function checkAgain() {
    setState({ kind: "loading" });
    setAttempt((current) => current + 1);
  }

  return (
    <Card className="w-full max-w-md">
      <CardHeader>
        <CardTitle>Status do sistema</CardTitle>
        <CardDescription>Consultado pelo navegador, direto na API.</CardDescription>
      </CardHeader>
      <CardContent aria-live="polite">
        <StatusDetails state={state} />
      </CardContent>
      <CardFooter>
        <Button variant="outline" onClick={checkAgain} disabled={state.kind === "loading"}>
          Verificar de novo
        </Button>
      </CardFooter>
    </Card>
  );
}

function StatusDetails({ state }: { state: State }) {
  if (state.kind === "loading") {
    return <p className="text-muted-foreground">Verificando…</p>;
  }

  if (state.kind === "unreachable") {
    return (
      <p>
        Não foi possível falar com a API. Verifique se o backend está rodando e se a origem desta
        página está em <code>CORS_ORIGINS</code>.
      </p>
    );
  }

  const { health } = state;
  return (
    <dl className="grid grid-cols-[1fr_auto] gap-y-3">
      <StatusRow label="API" ok text="No ar" />
      <StatusRow
        label="Banco de dados"
        ok={health.database === "ok"}
        text={health.database === "ok" ? "Conectado" : "Fora do ar"}
      />
      <StatusRow
        label="pgvector"
        ok={health.pgvector_version !== null}
        text={health.pgvector_version ?? "Indisponível"}
      />
    </dl>
  );
}

function StatusRow({ label, ok, text }: { label: string; ok: boolean; text: string }) {
  return (
    <>
      <dt>{label}</dt>
      <dd className="text-right">
        <Badge variant={ok ? "secondary" : "destructive"}>{text}</Badge>
      </dd>
    </>
  );
}
