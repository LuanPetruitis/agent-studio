"use client";

import { type SubmitEvent, useId, useState } from "react";

import { Notice } from "@/components/notice";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  deleteKey,
  describeKeyError,
  type PROVIDERS,
  type ProviderKey,
  saveKey,
  testKey,
} from "@/lib/provider-keys";

type Props = { provider: (typeof PROVIDERS)[number]; initial: ProviderKey | null };
type Mode = "view" | "replacing" | "removing";
type Task = "saving" | "testing" | "removing";
type Result = { tone: "success" | "error"; text: string };

const date = (value: string) =>
  new Date(value).toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" });

export function KeyCard({ provider, initial }: Props) {
  const [saved, setSaved] = useState(initial);
  const [mode, setMode] = useState<Mode>("view");
  const [key, setKey] = useState("");
  const [task, setTask] = useState<Task | null>(null);
  const [result, setResult] = useState<Result | null>(null);
  const id = useId();
  const typing = saved === null || mode === "replacing";

  async function run(name: Task, action: () => Promise<string>) {
    if (task) return;
    setTask(name);
    setResult(null);
    try {
      setResult({ tone: "success", text: await action() });
    } catch (error) {
      setResult({ tone: "error", text: describeKeyError(error, provider.company) });
    } finally {
      setTask(null);
    }
  }

  function save(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    void run("saving", async () => {
      setSaved(await saveKey(provider.id, key));
      change("view");
      return "Chave conferida e salva.";
    });
  }

  const test = () =>
    run("testing", async () => {
      await testKey(provider.id);
      return `A ${provider.company} aceitou a chave.`;
    });

  const remove = () =>
    run("removing", async () => {
      await deleteKey(provider.id);
      setSaved(null);
      change("view");
      return "Chave removida daqui. Para invalidá-la, revogue também no site do provedor.";
    });

  function change(next: Mode) {
    setMode(next);
    setKey(""); // does not stay in the page longer than needed
    setResult(null);
  }

  return (
    <Card role="group" aria-labelledby={`${id}-title`}>
      <CardHeader>
        <CardTitle role="heading" aria-level={3} id={`${id}-title`}>
          {provider.name}
        </CardTitle>
        <CardDescription>
          {provider.company}
          {saved && (
            <>
              {" · "}
              <span className="font-mono text-foreground">
                <span aria-hidden>••••&nbsp;</span>
                <span className="sr-only">chave terminada em </span>
                {saved.last_four}
              </span>
              {` · salva em ${date(saved.saved_at)}`}
            </>
          )}
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-3">
        {typing && (
          <form onSubmit={save} noValidate className="space-y-3">
            <div className="space-y-1.5">
              <Label htmlFor={`${id}-key`}>{saved ? "Nova chave" : "Chave de API"}</Label>
              <Input
                id={`${id}-key`}
                type="password"
                // It is not the password of this site: the browser should not offer to keep it
                autoComplete="off"
                spellCheck={false}
                value={key}
                aria-describedby={`${id}-help`}
                onChange={(event) => setKey(event.target.value)}
              />
              <p id={`${id}-help`} className="text-sm text-muted-foreground">
                Crie uma em{" "}
                <a
                  href={provider.createAt}
                  target="_blank"
                  rel="noreferrer"
                  className="text-foreground underline underline-offset-4"
                >
                  {new URL(provider.createAt).host}
                </a>
                , com um limite de gasto baixo.{provider.warning && ` ${provider.warning}`}
              </p>
            </div>
            <div className="flex gap-2">
              <Button type="submit" disabled={task !== null || key.trim() === ""}>
                {task === "saving" ? "Conferindo…" : "Conferir e salvar"}
              </Button>
              {saved && (
                <Button
                  type="button"
                  variant="ghost"
                  disabled={task !== null}
                  onClick={() => change("view")}
                >
                  Cancelar
                </Button>
              )}
            </div>
          </form>
        )}

        {saved && mode === "view" && (
          <div className="flex flex-wrap gap-2">
            <Button variant="outline" disabled={task !== null} onClick={test}>
              {task === "testing" ? "Testando…" : "Testar"}
            </Button>
            <Button variant="outline" disabled={task !== null} onClick={() => change("replacing")}>
              Trocar
            </Button>
            <Button variant="ghost" disabled={task !== null} onClick={() => change("removing")}>
              Remover
            </Button>
          </div>
        )}

        {saved && mode === "removing" && (
          <div className="space-y-3">
            <p>Remover a chave terminada em {saved.last_four}? Ela não poderá ser recuperada.</p>
            <div className="flex gap-2">
              <Button variant="destructive" disabled={task !== null} onClick={remove}>
                {task === "removing" ? "Removendo…" : "Sim, remover"}
              </Button>
              <Button variant="ghost" disabled={task !== null} onClick={() => change("view")}>
                Cancelar
              </Button>
            </div>
          </div>
        )}

        {result && <Notice tone={result.tone}>{result.text}</Notice>}
      </CardContent>
    </Card>
  );
}
