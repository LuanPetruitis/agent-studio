import { ApiError, request } from "@/lib/api";

// These types mirror backend/app/schemas/document.py

export type AgentDocument = {
  id: string;
  name: string;
  kind: "pdf" | "docx" | "txt" | "md" | "jpg" | "png";
  size_bytes: number;
  status: "queued" | "processing" | "ready" | "failed";
  /** Why it failed, as a code. */
  error: string | null;
  /** Empty, or impossible to read: the agent does not know what they say. */
  pages_without_text: number;
  /** Read from a photo or a scan, with possible mistakes. */
  pages_from_images: number;
  created_at: string;
};

export type DocumentText = {
  name: string;
  pages_without_text: number;
  pages_from_images: number;
  sections: { text: string; page: number | null; headings: string[] }[];
};

export const EXTENSIONS = [".pdf", ".docx", ".txt", ".md", ".jpg", ".jpeg", ".png"];
const MAX_BYTES = 10 * 1024 * 1024;
// 10 MB in a slow connection
const UPLOAD_TIMEOUT_MS = 180_000;

const base = (agentId: string) => `/agents/${encodeURIComponent(agentId)}/documents`;

export function listDocuments(agentId: string, signal?: AbortSignal): Promise<AgentDocument[]> {
  return request(base(agentId), { signal });
}

/** The file is only received here. It is read later: follow its status in the list. */
export function uploadDocument(
  agentId: string,
  file: File,
  signal?: AbortSignal,
): Promise<AgentDocument> {
  const body = new FormData();
  body.append("file", file);
  return request(base(agentId), {
    method: "POST",
    body,
    signal,
    timeout: UPLOAD_TIMEOUT_MS,
  });
}

export function getDocumentText(agentId: string, id: string): Promise<DocumentText> {
  return request(`${base(agentId)}/${encodeURIComponent(id)}/text`);
}

export async function deleteDocument(agentId: string, id: string): Promise<void> {
  try {
    await request(`${base(agentId)}/${encodeURIComponent(id)}`, {
      method: "DELETE",
    });
  } catch (error) {
    // Already deleted in another tab: what the person wanted is done
    if (!(error instanceof ApiError && error.status === 404)) throw error;
  }
}

/** What can be known without sending the file. The API checks everything again. */
export function findProblem(file: File): string | null {
  const name = file.name.toLowerCase();
  if (!EXTENSIONS.some((extension) => name.endsWith(extension))) return PROBLEMS.unsupported_file;
  if (file.size === 0) return PROBLEMS.empty_file;
  if (file.size > MAX_BYTES) return PROBLEMS.file_too_large;
  return null;
}

const PROBLEMS: Record<string, string> = {
  unsupported_file: "Formato não aceito. Use PDF, DOCX, TXT, MD, JPG ou PNG.",
  empty_file: "O arquivo está vazio.",
  file_too_large: "O arquivo passa de 10 MB.",
  wrong_content: "O conteúdo não corresponde à extensão, ou o arquivo está danificado.",
  too_many_documents: "O agente já tem 50 documentos. Apague algum para enviar outro.",
};

export function describeUploadError(error: unknown): string {
  if (!(error instanceof ApiError)) return "A conexão caiu durante o envio. Tente de novo.";
  const body = error.body as { code?: string; existing_name?: string } | null;
  if (body?.code === "duplicate_document") {
    return `O agente já tem este conteúdo, com o nome “${body.existing_name}”.`;
  }
  if (error.status === 401) return "Sua sessão terminou. Entre de novo para continuar.";
  return PROBLEMS[body?.code ?? ""] ?? "A API recusou o arquivo. Tente de novo.";
}

const FAILURES: Record<string, string> = {
  protected_file: "O arquivo tem senha. Envie uma versão sem senha.",
  unreadable_file: "O arquivo está danificado e não pôde ser lido.",
  no_text:
    "Nenhum texto encontrado. Se for uma foto ou um documento escaneado, tente uma imagem mais nítida.",
  too_complex: "O arquivo é grande ou complexo demais para ser lido. Tente dividi-lo em partes.",
};

export function describeFailure(code: string | null): string {
  return FAILURES[code ?? ""] ?? "Não foi possível ler o arquivo. Apague-o e envie de novo.";
}

export function describeSize(bytes: number): string {
  const [value, unit] = bytes < 1024 * 1024 ? [bytes / 1024, "KB"] : [bytes / 1024 / 1024, "MB"];
  const digits = unit === "KB" ? 0 : 1;
  return `${Math.max(value, 1).toLocaleString("pt-BR", { maximumFractionDigits: digits })} ${unit}`;
}
