"use client";

import { useEffect, useState } from "react";

import { VersionDiff } from "@/components/agents/version-diff";
import { Notice } from "@/components/notice";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import {
  type Agent,
  type AgentVersion,
  changedFields,
  CONFIG_LABELS,
  describeSaveError,
  listVersions,
  toDraft,
} from "@/lib/agents";

type Props = {
  agent: Agent;
  /** The form has changes that restoring would discard. */
  unsaved: boolean;
  /** Returns the number of the version created. Throw to show the error. */
  onRestore: (version: AgentVersion) => Promise<number>;
  /** Someone saved a newer version: load the agent again. */
  onConflict: () => void;
};

type Result = { tone: "success" | "error"; text: string };

const date = (value: string) =>
  new Date(value).toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" });

export function VersionHistory({ agent, unsaved, onRestore, onConflict }: Props) {
  const [versions, setVersions] = useState<AgentVersion[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [openNumber, setOpenNumber] = useState<number | null>(null);
  const [restoring, setRestoring] = useState(false);
  const [result, setResult] = useState<Result | null>(null);

  const current = agent.current_version;

  // current.number: each saved version changes the history
  useEffect(() => {
    const controller = new AbortController();
    listVersions(agent.id, controller.signal)
      .then((loaded) => {
        setVersions(loaded);
        setFailed(false);
      })
      .catch(() => {
        if (!controller.signal.aborted) setFailed(true);
      });
    return () => controller.abort();
  }, [agent.id, current.number, attempt]);

  async function restore(version: AgentVersion) {
    if (
      unsaved &&
      !window.confirm("Há alterações não salvas no formulário. Restaurar e descartá-las?")
    ) {
      return;
    }
    setRestoring(true);
    setResult(null);
    try {
      const created = await onRestore(version);
      setOpenNumber(null);
      setResult({
        tone: "success",
        text: `Versão ${version.number} restaurada como versão ${created}.`,
      });
    } catch (caught) {
      const error = describeSaveError(caught, toDraft(agent));
      if (error.kind === "conflict") onConflict();
      setResult({ tone: "error", text: describeRestoreError(error) });
    } finally {
      setRestoring(false);
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle role="heading" aria-level={2}>
          Histórico de versões
        </CardTitle>
        <CardDescription>Cada mudança na configuração cria uma versão.</CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        {result && <Notice tone={result.tone}>{result.text}</Notice>}
        {failed && (
          <Notice>
            <p>Não foi possível carregar o histórico.</p>
            <Button
              variant="outline"
              className="w-fit"
              onClick={() => setAttempt((number) => number + 1)}
            >
              Tentar de novo
            </Button>
          </Notice>
        )}
        {versions === null && !failed && (
          <p className="text-muted-foreground">Carregando histórico…</p>
        )}
        {versions && (
          <ol className="max-h-[32rem] divide-y overflow-y-auto rounded-lg border">
            {versions.map((version, index) => {
              const previous = versions.at(index + 1);
              const isOpen = openNumber === version.number;
              return (
                <li key={version.id} className="space-y-3 p-3">
                  <div className="flex items-start gap-3">
                    <div className="min-w-0 flex-1 space-y-1">
                      <p className="flex flex-wrap items-center gap-2 text-sm font-medium">
                        Versão {version.number}
                        {version.number === current.number && (
                          <Badge variant="secondary">atual</Badge>
                        )}
                        <time
                          dateTime={version.created_at}
                          className="font-normal text-muted-foreground"
                        >
                          {date(version.created_at)}
                        </time>
                      </p>
                      <p className="text-sm text-muted-foreground">
                        {summarize(version, versions.slice(index + 1))}
                      </p>
                    </div>
                    <Button
                      variant="ghost"
                      size="sm"
                      aria-expanded={isOpen}
                      aria-label={`Detalhes da versão ${version.number}`}
                      onClick={() => setOpenNumber(isOpen ? null : version.number)}
                    >
                      {isOpen ? "Fechar" : "Detalhes"}
                    </Button>
                  </div>
                  {isOpen && (
                    <Details
                      version={version}
                      previous={previous}
                      current={current}
                      restoring={restoring}
                      onRestore={() => restore(version)}
                    />
                  )}
                </li>
              );
            })}
          </ol>
        )}
      </CardContent>
    </Card>
  );
}

/** `older` goes from the previous version to the first one. */
function summarize(version: AgentVersion, older: AgentVersion[]): string {
  const [previous] = older;
  if (!previous) return "Versão inicial";
  const equal = older.find((other) => changedFields(other.config, version.config).length === 0);
  if (equal) return `Igual à versão ${equal.number}`;
  const labels = changedFields(previous.config, version.config).map(
    (field) => CONFIG_LABELS[field],
  );
  return `Mudou: ${labels.join(" · ")}`;
}

function describeRestoreError(error: ReturnType<typeof describeSaveError>): string {
  switch (error.kind) {
    case "conflict":
      return `Alguém salvou a versão ${error.currentVersion} antes. Nada foi restaurado: confira o histórico atualizado.`;
    case "fields":
      // For example, a model that is no longer offered
      return `Esta versão tem valores que não são mais aceitos em: ${Object.keys(error.fields)
        .map((field) => CONFIG_LABELS[field as keyof typeof CONFIG_LABELS] ?? field)
        .join(", ")}.`;
    case "other":
      return error.message;
  }
}

function Details({
  version,
  previous,
  current,
  restoring,
  onRestore,
}: {
  version: AgentVersion;
  previous?: AgentVersion;
  current: AgentVersion;
  restoring: boolean;
  onRestore: () => void;
}) {
  const isCurrent = version.number === current.number;
  const sameAsCurrent = changedFields(current.config, version.config).length === 0;
  return (
    <div className="space-y-4">
      {previous && (
        <VersionDiff
          title={`O que mudou da versão ${previous.number} para a ${version.number}`}
          before={previous.config}
          after={version.config}
        />
      )}
      {!isCurrent && !sameAsCurrent && (
        <VersionDiff
          title={`O que muda no agente se você restaurar a versão ${version.number}`}
          before={current.config}
          after={version.config}
        />
      )}
      {!isCurrent &&
        (sameAsCurrent ? (
          <p className="text-sm">A configuração é igual à atual.</p>
        ) : (
          <Button variant="outline" disabled={restoring} onClick={onRestore}>
            {restoring ? "Restaurando…" : `Restaurar a versão ${version.number}`}
          </Button>
        ))}
      {isCurrent && !previous && (
        <p className="text-sm">Ainda não há outra versão para comparar.</p>
      )}
    </div>
  );
}
