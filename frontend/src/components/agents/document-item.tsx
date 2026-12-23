import { useState } from "react";

import { Notice } from "@/components/notice";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  type AgentDocument,
  deleteDocument,
  describeFailure,
  describeSize,
  getDocumentText,
} from "@/lib/documents";

const STATUS = {
  queued: { label: "Na fila", variant: "outline" },
  processing: { label: "Lendo…", variant: "secondary" },
  ready: { label: "Pronto", variant: "default" },
  failed: { label: "Falhou", variant: "destructive" },
} as const;

// Enough to see if the reading went well, without freezing the page with a whole book
const PREVIEW_LENGTH = 20_000;

type Props = {
  agentId: string;
  document: AgentDocument;
  onDeleted: () => void;
};

export function DocumentItem({ agentId, document, onDeleted }: Props) {
  const [text, setText] = useState<string | null>(null);
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const { label, variant } = STATUS[document.status];
  const { pages_without_text: pages, pages_from_images: fromImages } = document;

  async function run(action: () => Promise<void>, problem: string) {
    if (busy) return;
    setBusy(true);
    setError(null);
    try {
      await action();
    } catch {
      setError(problem);
    } finally {
      setBusy(false);
    }
  }

  const showText = () =>
    run(async () => {
      const { sections } = await getDocumentText(agentId, document.id);
      setText(sections.map((section) => section.text).join("\n\n"));
    }, "Não foi possível carregar o texto. Tente de novo.");

  const remove = () =>
    run(async () => {
      await deleteDocument(agentId, document.id);
      onDeleted();
    }, "Não foi possível apagar. Tente de novo.");

  return (
    <li className="space-y-2 p-3 text-sm">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
        <div className="min-w-0 flex-1 basis-48">
          <p className="font-medium break-words">{document.name}</p>
          <p className="text-xs text-muted-foreground">
            {document.kind.toUpperCase()} · {describeSize(document.size_bytes)} ·{" "}
            {new Date(document.created_at).toLocaleDateString("pt-BR")}
          </p>
        </div>
        <Badge variant={variant}>{label}</Badge>
        <div className="flex gap-1">
          {document.status === "ready" && (
            <Button
              variant="ghost"
              size="sm"
              aria-expanded={text !== null}
              aria-label={`${text === null ? "Ver" : "Fechar"} texto de ${document.name}`}
              disabled={busy}
              onClick={() => (text === null ? showText() : setText(null))}
            >
              {text === null ? "Ver texto" : "Fechar texto"}
            </Button>
          )}
          {!confirming && (
            <Button
              variant="ghost"
              size="sm"
              aria-label={`Apagar ${document.name}`}
              disabled={busy}
              onClick={() => setConfirming(true)}
            >
              Apagar
            </Button>
          )}
        </div>
      </div>

      {document.status === "failed" && <p>{describeFailure(document.error)}</p>}
      {document.status === "ready" && pages > 0 && (
        <p>
          {pages === 1 ? "1 página vazia ou ilegível" : `${pages} páginas vazias ou ilegíveis`}. O
          agente não sabe o que {pages === 1 ? "ela diz" : "elas dizem"}.
        </p>
      )}
      {document.status === "ready" && fromImages > 0 && (
        <p>
          {document.kind === "pdf"
            ? `Texto lido da imagem de ${fromImages === 1 ? "1 página" : `${fromImages} páginas`}.`
            : "Texto lido da imagem."}{" "}
          Pode haver letras ou números trocados: confira em “Ver texto”.
        </p>
      )}

      {confirming && (
        <div className="space-y-2 rounded-lg border p-3">
          <p>
            Apagar este documento? O agente deixa de consultá-lo. Os trechos já citados continuam
            nas conversas antigas.
          </p>
          <div className="flex gap-2">
            <Button variant="destructive" size="sm" disabled={busy} onClick={remove}>
              {busy ? "Apagando…" : "Sim, apagar"}
            </Button>
            <Button variant="ghost" size="sm" disabled={busy} onClick={() => setConfirming(false)}>
              Cancelar
            </Button>
          </div>
        </div>
      )}

      {error && <Notice>{error}</Notice>}

      {text !== null && (
        <div>
          <p className="mb-1 text-xs text-muted-foreground">
            O que o agente conseguiu ler
            {text.length > PREVIEW_LENGTH && " (só o começo)"}:
          </p>
          {/* As plain text: the content of a file is not trusted */}
          <p
            tabIndex={0}
            role="region"
            aria-label={`Texto de ${document.name}`}
            className="max-h-72 overflow-y-auto rounded-lg bg-muted p-3 text-xs break-words whitespace-pre-wrap"
          >
            {text.slice(0, PREVIEW_LENGTH)}
          </p>
        </div>
      )}
    </li>
  );
}
