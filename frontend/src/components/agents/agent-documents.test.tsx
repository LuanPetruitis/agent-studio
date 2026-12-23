import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { AgentDocuments } from "@/components/agents/agent-documents";
import { AgentEditor } from "@/components/agents/edit-agent";
import { type AgentDocument, describeSize } from "@/lib/documents";
import { agent, mockRoutes, savedKeys } from "@/test-helpers";

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn() }) }));

const LIST = "GET /agents/a1/documents";
const SEND = "POST /agents/a1/documents";

// Only the timers of the screen: the ones of the test library keep working
beforeEach(() => void vi.useFakeTimers({ shouldAdvanceTime: true }));
afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

const doc = (id: string, changes: Partial<AgentDocument> = {}): AgentDocument => ({
  id,
  name: `${id}.pdf`,
  kind: "pdf",
  size_bytes: 1_500_000,
  status: "ready",
  error: null,
  pages_without_text: 0,
  pages_from_images: 0,
  created_at: "2026-12-23T12:00:00Z",
  ...changes,
});

const file = (name: string, content = "text") => new File([content], name);
const refusal = (status: number, body: object) => Response.json(body, { status });
const count = (calls: string[], key: string) => calls.filter((call) => call === key).length;
const pass = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms));

async function open(routes: Record<string, unknown>) {
  const api = mockRoutes(routes);
  const view = render(<AgentDocuments agentId="a1" />);
  const input = view.container.querySelector<HTMLInputElement>("input[type=file]")!;
  await waitFor(() => expect(screen.queryByText("Carregando documentos…")).toBeNull());
  return {
    ...api,
    ...view,
    // applyAccept: the browser lets the person choose any file, and so does a drop
    choose: (...files: File[]) => userEvent.setup({ applyAccept: false }).upload(input, files),
  };
}

test("follows a document until it is ready, then stops asking", async () => {
  const { calls, routes } = await open({
    [LIST]: [doc("a", { status: "queued" })],
  });
  expect(screen.getByText("Na fila")).toBeTruthy();

  routes[LIST] = [doc("a", { status: "processing" })];
  await pass(2_000);
  expect(screen.getByText("Lendo…")).toBeTruthy();
  routes[LIST] = [doc("a")];
  await pass(2_000);
  expect(screen.getByText("Pronto")).toBeTruthy();

  const asked = count(calls, LIST);
  await pass(20_000);
  expect(count(calls, LIST)).toBe(asked);
});

test("leaving the page stops asking", async () => {
  const { calls, unmount } = await open({
    [LIST]: [doc("a", { status: "queued" })],
  });

  unmount();
  await pass(20_000);

  expect(count(calls, LIST)).toBe(1);
});

test("a failure of the network keeps the list and tries again", async () => {
  const { routes } = await open({ [LIST]: [doc("a", { status: "queued" })] });

  delete routes[LIST];
  await pass(2_000);
  expect(screen.getByRole("alert").textContent).toContain("Tentando de novo");
  expect(screen.getByText("a.pdf")).toBeTruthy();

  routes[LIST] = [doc("a")];
  await pass(5_000);
  expect(screen.queryByRole("alert")).toBeNull();
  expect(screen.getByText("Pronto")).toBeTruthy();
});

test("sends the good files and explains each bad one", async () => {
  const { calls, choose } = await open({ [LIST]: [], [SEND]: doc("a") });
  const big = file("big.pdf");
  Object.defineProperty(big, "size", { value: 10 * 1024 * 1024 + 1 });

  await choose(file("photo.heic"), file("empty.txt", ""), big, file("GOOD.PDF"));

  await waitFor(() => expect(count(calls, SEND)).toBe(1));
  const alert = await screen.findByRole("alert");
  expect(
    within(alert)
      .getAllByRole("listitem")
      .map((item) => item.textContent),
  ).toEqual([
    "photo.heic: Formato não aceito. Use PDF, DOCX, TXT, MD, JPG ou PNG.",
    "empty.txt: O arquivo está vazio.",
    "big.pdf: O arquivo passa de 10 MB.",
  ]);
});

test.each([
  [refusal(409, { code: "duplicate_document", existing_name: "old.pdf" }), "“old.pdf”"],
  [refusal(409, { code: "too_many_documents" }), "já tem 50"],
  [refusal(422, { code: "wrong_content" }), "não corresponde à extensão"],
  [refusal(500, {}), "A API recusou"],
  [undefined, "A conexão caiu"],
])("explains why the API did not accept a file (%#)", async (answer, text) => {
  const { choose } = await open({ [LIST]: [], [SEND]: answer });

  await choose(file("a.pdf"));

  expect((await screen.findByRole("alert")).textContent).toContain(text);
  expect(
    screen.getByRole<HTMLButtonElement>("button", { name: "Escolher arquivos" }).disabled,
  ).toBe(false);
});

test("a file can be dropped, and outside the box nothing happens", async () => {
  const { calls } = await open({ [LIST]: [], [SEND]: doc("a") });
  const dataTransfer = { files: [file("a.pdf")], types: ["Files"] };

  // false: the browser will not open the file in place of the page
  expect(fireEvent.drop(document.body, { dataTransfer })).toBe(false);
  expect(count(calls, SEND)).toBe(0);
  fireEvent.drop(screen.getByRole("button", { name: "Escolher arquivos" }), {
    dataTransfer,
  });

  await waitFor(() => expect(count(calls, SEND)).toBe(1));
});

test("a failed document says why, and pages with problems are announced", async () => {
  await open({
    [LIST]: [
      doc("a", { status: "failed", error: "protected_file" }),
      doc("b", { status: "failed", error: "something_new" }),
      doc("c", { pages_without_text: 3 }),
      doc("d", { pages_without_text: 1 }),
      doc("e", { pages_from_images: 2 }),
      doc("f", { pages_from_images: 1 }),
      doc("g", { pages_from_images: 1, kind: "jpg" }),
      doc("h"),
    ],
  });

  expect(screen.getByText(/tem senha/)).toBeTruthy();
  expect(screen.getByText(/Não foi possível ler o arquivo/)).toBeTruthy();
  expect(
    screen.getByText(/^3 páginas vazias ou ilegíveis\. O agente não sabe o que elas dizem/),
  ).toBeTruthy();
  expect(
    screen.getByText(/^1 página vazia ou ilegível\. O agente não sabe o que ela diz/),
  ).toBeTruthy();
  expect(screen.getByText(/^Texto lido da imagem de 2 páginas\. Pode haver/)).toBeTruthy();
  expect(screen.getByText(/^Texto lido da imagem de 1 página\. Pode haver/)).toBeTruthy();
  expect(screen.getByText(/^Texto lido da imagem\. Pode haver/)).toBeTruthy();
  expect(screen.getAllByText(/^Texto lido da imagem/)).toHaveLength(3);
  expect(screen.queryByRole("button", { name: "Ver texto de a.pdf" })).toBeNull();
});

test("deletes only after a confirmation", async () => {
  const { calls, routes } = await open({
    [LIST]: [doc("a"), doc("b")],
    "DELETE /agents/a1/documents/a": new Response(null, { status: 204 }),
  });

  await userEvent.click(screen.getByRole("button", { name: "Apagar a.pdf" }));
  await userEvent.click(screen.getByRole("button", { name: "Cancelar" }));
  await userEvent.click(screen.getByRole("button", { name: "Apagar a.pdf" }));
  expect(calls).toEqual([LIST]);
  routes[LIST] = [doc("b")];
  await userEvent.click(screen.getByRole("button", { name: "Sim, apagar" }));

  await waitFor(() => expect(screen.queryByText("a.pdf")).toBeNull());
  expect(screen.getByText("b.pdf")).toBeTruthy();
});

test("a document deleted in another tab just disappears, and a failure is told", async () => {
  const remove = "DELETE /agents/a1/documents/a";
  const { routes } = await open({
    [LIST]: [doc("a")],
    [remove]: refusal(500, {}),
  });

  await userEvent.click(screen.getByRole("button", { name: "Apagar a.pdf" }));
  await userEvent.click(screen.getByRole("button", { name: "Sim, apagar" }));
  expect((await screen.findByRole("alert")).textContent).toContain("Não foi possível apagar");

  routes[remove] = refusal(404, {});
  routes[LIST] = [];
  await userEvent.click(screen.getByRole("button", { name: "Sim, apagar" }));
  expect(await screen.findByText(/Nenhum documento ainda/)).toBeTruthy();
});

test("shows what was read, as plain text and only the beginning of a book", async () => {
  const sections = [
    { text: "<b>Regras</b>", page: 1, headings: [] },
    { text: "x".repeat(30_000), page: 2, headings: [] },
  ];
  await open({
    [LIST]: [doc("a")],
    "GET /agents/a1/documents/a/text": { name: "a.pdf", sections },
  });

  await userEvent.click(screen.getByRole("button", { name: "Ver texto de a.pdf" }));

  const text = await screen.findByRole("region", { name: "Texto de a.pdf" });
  expect(text.textContent).toMatch(/^<b>Regras<\/b>\n\nxxx/);
  expect(text.textContent).toHaveLength(20_000);
  expect(screen.getByText(/só o começo/)).toBeTruthy();
  await userEvent.click(screen.getByRole("button", { name: "Fechar texto de a.pdf" }));
  expect(screen.queryByRole("region", { name: "Texto de a.pdf" })).toBeNull();
});

test("the tab loads the documents only when opened, and keeps the form as it was", async () => {
  const { calls } = mockRoutes({
    "GET /agents/a1": agent,
    "GET /provider-keys": savedKeys("anthropic"),
    [LIST]: [doc("a")],
  });
  render(<AgentEditor id="a1" />);
  await userEvent.type(await screen.findByLabelText("Nome"), " 2");
  expect(calls).not.toContain(LIST);

  await userEvent.click(screen.getByRole("button", { name: "Documentos" }));
  expect(await screen.findByText("a.pdf")).toBeTruthy();
  await userEvent.click(screen.getByRole("button", { name: "Configuração" }));

  expect(screen.getByLabelText<HTMLInputElement>("Nome").value).toBe("Bia 2");
  expect(count(calls, LIST)).toBe(1);
});

test("sizes are short", () => {
  expect([10, 1_500, 1_500_000].map(describeSize)).toEqual(["1 KB", "1 KB", "1,4 MB"]);
});
