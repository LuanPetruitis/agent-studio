"use client";

import { type DragEvent, useEffect, useRef, useState } from "react";

import { DocumentItem } from "@/components/agents/document-item";
import { useDocuments } from "@/components/agents/use-documents";
import { Notice } from "@/components/notice";
import { Button } from "@/components/ui/button";
import { describeUploadError, EXTENSIONS, findProblem, uploadDocument } from "@/lib/documents";
import { cn } from "@/lib/utils";

const hasFiles = (event: { dataTransfer: DataTransfer | null }) =>
  event.dataTransfer?.types.includes("Files") ?? false;

/** What the agent can consult: send, follow and delete. */
export function AgentDocuments({ agentId }: { agentId: string }) {
  const { documents, failed, refresh } = useDocuments(agentId);
  // The files that were chosen and are not on the server yet
  const [sending, setSending] = useState<string[]>([]);
  const [problems, setProblems] = useState<{ name: string; text: string }[]>([]);
  const [dragging, setDragging] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);
  const controllerRef = useRef<AbortController | null>(null);

  useEffect(() => () => controllerRef.current?.abort(), []);

  // A file dropped outside the box would open in place of the page, and lose what was typed
  useEffect(() => {
    const ignore = (event: globalThis.DragEvent) => {
      if (hasFiles(event)) event.preventDefault();
    };
    window.addEventListener("dragover", ignore);
    window.addEventListener("drop", ignore);
    return () => {
      window.removeEventListener("dragover", ignore);
      window.removeEventListener("drop", ignore);
    };
  }, []);

  const busy = sending.length > 0;

  async function send(files: File[]) {
    if (busy || files.length === 0) return;
    const controller = new AbortController();
    controllerRef.current = controller;
    setProblems([]);
    setSending(files.map((file) => file.name));

    // One at a time: a failure says exactly which file it is about, and memory stays low
    for (const [index, file] of files.entries()) {
      let problem = findProblem(file);
      if (!problem) {
        try {
          await uploadDocument(agentId, file, controller.signal);
        } catch (error) {
          problem = describeUploadError(error);
        }
      }
      if (controller.signal.aborted) return;
      if (problem) {
        const text = problem;
        setProblems((current) => [...current, { name: file.name, text }]);
      }
      setSending(files.slice(index + 1).map(({ name }) => name));
      refresh();
    }
  }

  function drop(event: DragEvent) {
    event.preventDefault();
    setDragging(false);
    void send([...event.dataTransfer.files]);
  }

  return (
    <section aria-label="Documentos" className="space-y-4">
      <p className="text-sm text-muted-foreground">
        O agente consulta estes arquivos e mostra de onde tirou cada resposta. As mudanças valem na
        hora, em todas as versões e conversas dele.
      </p>

      <div
        onDragOver={(event) => {
          if (!hasFiles(event)) return;
          event.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={drop}
        className={cn(
          "flex flex-col items-center gap-2 rounded-xl border border-dashed p-6 text-center",
          dragging && "border-primary bg-primary/5",
        )}
      >
        <input
          ref={inputRef}
          type="file"
          multiple
          hidden
          aria-label="Arquivos"
          accept={EXTENSIONS.join(",")}
          onChange={({ currentTarget: input }) => {
            void send([...(input.files ?? [])]);
            input.value = ""; // or choosing the same file again would do nothing
          }}
        />
        <Button disabled={busy} onClick={() => inputRef.current?.click()}>
          {busy ? "Enviando…" : "Escolher arquivos"}
        </Button>
        <p className="text-sm text-muted-foreground">
          {busy ? (
            <>
              <span className="break-all">{sending[0]}</span>
              {sending.length > 1 && ` · faltam ${sending.length}`}
            </>
          ) : (
            "ou arraste para cá. PDF, DOCX, TXT, MD ou fotos (JPG e PNG), até 10 MB cada e 50 por agente."
          )}
        </p>
      </div>

      {problems.length > 0 && (
        <Notice>
          <ul className="space-y-1">
            {problems.map(({ name, text }, index) => (
              <li key={index}>
                <span className="font-medium break-all">{name}</span>: {text}
              </li>
            ))}
          </ul>
        </Notice>
      )}

      {failed && (
        <Notice>
          {documents
            ? "Não foi possível atualizar a lista. Tentando de novo…"
            : "Não foi possível carregar os documentos. Tentando de novo…"}
        </Notice>
      )}
      {!documents && !failed && <p className="text-muted-foreground">Carregando documentos…</p>}
      {documents?.length === 0 && !busy && (
        <p className="text-sm">
          Nenhum documento ainda. Sem eles, o agente responde só com o que o modelo já sabe.
        </p>
      )}
      {documents && documents.length > 0 && (
        <ul aria-label="Documentos enviados" className="divide-y rounded-xl border">
          {documents.map((document) => (
            <DocumentItem
              key={document.id}
              agentId={agentId}
              document={document}
              onDeleted={refresh}
            />
          ))}
        </ul>
      )}
    </section>
  );
}
