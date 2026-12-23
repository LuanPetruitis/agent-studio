import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Activity } from "react";
import { afterEach, expect, test } from "vitest";

import { Chat } from "@/components/chat/chat";
import { describeMetrics } from "@/components/chat/message-bubble";
import { agent, agentAt, conversationWith, mockApi, question, reply } from "@/test-helpers";

afterEach(async () => {
  // An interrupted chat keeps asking the server for a moment, and would take the answers that
  // belong to the next test. A failure of the provider ends it at once.
  for (const stream of openStreams.splice(0)) {
    stream.send("error", { code: "unavailable", detail: "…" });
  }
  await waitFor(() => expect(screen.queryByText("O agente está respondendo.")).toBeNull());
  cleanup();
});

const openStreams: ReturnType<ReturnType<typeof mockApi>["stream"]>[] = [];

const box = () => screen.getByLabelText<HTMLTextAreaElement>("Mensagem");
const button = (name: string) => screen.getByRole<HTMLButtonElement>("button", { name });
const partial = { ...reply, text: "Olá, tu", outcome: "stopped", cost_usd: null } as const;

/** Send "Oi" in a new conversation and wait for the first piece of the answer. */
async function ask() {
  const api = mockApi({ keys: ["anthropic"] });
  api.answer(conversationWith(), 201);
  const stream = api.stream();
  const view = render(
    <Activity mode="visible">
      <Chat agent={agent} />
    </Activity>,
  );
  await userEvent.type(box(), "Oi{Enter}");
  await screen.findByText("Pensando…");
  stream.send("text", { text: "Olá, " });
  await screen.findByText("Olá,");
  return { api, stream, view };
}

async function askAndFinish() {
  const { api, stream, view } = await ask();
  stream.send("done", reply);
  await screen.findByText("Olá, tudo bem?");
  return { api, view };
}

test("opening the page creates no conversation", () => {
  const api = mockApi({ keys: ["anthropic"] });
  render(<Chat agent={agent} />);

  expect(api.calls()).toHaveLength(0);
  expect(button("Enviar").disabled).toBe(true);
});

test("shows the answer while it is written, then the saved one with its numbers", async () => {
  const { api } = await askAndFinish();

  expect(screen.getByText("Bem-vindo!")).toBeTruthy();
  expect(screen.getAllByText("Oi")).toHaveLength(1);
  expect(screen.getByText(/US\$ 0,000135/)).toBeTruthy();
  expect(box().value).toBe("");
  expect(api.calls().map((call) => `${call.method} ${call.path}`)).toEqual([
    "POST /agents/a1/conversations",
    "POST /conversations/c1/messages",
  ]);
});

test("the second message goes to the same conversation", async () => {
  const { api } = await askAndFinish();
  openStreams.push(api.stream());

  await userEvent.type(box(), "E agora?{Enter}");

  await waitFor(() => expect(api.calls()).toHaveLength(3));
  expect(api.calls()[2]).toMatchObject({
    path: "/conversations/c1/messages",
    body: { text: "E agora?" },
  });
});

test("Shift+Enter breaks the line, and Enter of an accent does not send", async () => {
  const api = mockApi({ keys: ["anthropic"] });
  render(<Chat agent={agent} />);

  await userEvent.type(box(), "a{Shift>}{Enter}{/Shift}b");
  fireEvent.keyDown(box(), { key: "Enter", isComposing: true });

  expect(box().value).toBe("a\nb");
  expect(api.calls()).toHaveLength(0);
});

test("does not send twice while the agent answers", async () => {
  const { api, stream } = await ask();
  openStreams.push(stream);

  await userEvent.type(box(), "De novo{Enter}");

  expect(api.calls()).toHaveLength(2);
  expect(box().value).toContain("De novo");
});

test("stopping shows what the server saved", async () => {
  const { api } = await ask();
  // The server needs a moment to save: the first look still finds nothing
  api.answer(conversationWith());
  api.answer(conversationWith(question, partial));

  await userEvent.click(button("Parar"));

  await screen.findByText("Resposta interrompida.");
  expect(screen.getByText("Olá, tu")).toBeTruthy();
  expect(screen.getByText(/custo desconhecido/)).toBeTruthy();
  expect(screen.queryByRole("alert")).toBeNull();
  expect(box().value).toBe("");
});

test("when nothing was saved, gives the question back", async () => {
  const { api, stream } = await ask();
  for (let i = 0; i < 4; i++) api.answer(conversationWith());

  stream.cut();

  await waitFor(() => expect(screen.getByRole("alert").textContent).toMatch(/conexão caiu/), {
    timeout: 3000,
  });
  expect(box().value).toBe("Oi");
  expect(screen.queryByText("Olá,")).toBeNull();
});

test.each([
  ["unreachable", /internet do servidor/],
  ["unavailable", /sobrecarregado/],
  ["rejected", /chave e o saldo/],
])("the failure %s is explained and can be tried again", async (code, explanation) => {
  const { api, stream } = await ask();

  stream.send("error", { code, detail: "…" });

  expect((await screen.findByRole("alert")).textContent).toMatch(explanation);
  expect(box().value).toBe("Oi");
  expect(api.calls()).toHaveLength(2); // nothing was saved, so there is nothing to look for
});

test.each([
  ["agent_archived", /foi arquivado/],
  ["conversation_busy", /terminando a resposta anterior/],
])("explains the conflict %s", async (code, explanation) => {
  const api = mockApi({ keys: ["anthropic"] });
  api.answer(conversationWith(), 201);
  api.answer({ detail: "…", code }, 409);
  render(<Chat agent={agent} />);

  await userEvent.type(box(), "Oi{Enter}");

  expect((await screen.findByRole("alert")).textContent).toMatch(explanation);
  expect(box().value).toBe("Oi");
});

test.each([
  ["missing_provider_key", /Falta a sua chave/],
  ["key_unreadable", /não pode mais ser lida/],
])("the key problem %s leads to the settings and keeps the question", async (code, explanation) => {
  const api = mockApi({ keys: [] });
  api.answer(conversationWith(), 201);
  api.answer({ detail: "…", code }, 409);
  render(<Chat agent={agent} />);
  await screen.findByText(/ainda não cadastrou/);

  await userEvent.type(box(), "Oi{Enter}");

  expect((await screen.findByRole("alert")).textContent).toMatch(explanation);
  // one explanation at a time
  expect(screen.queryByText(/ainda não cadastrou/)).toBeNull();
  const link = screen.getByRole("link", { name: "Abrir Configurações" });
  expect(link.getAttribute("href")).toBe("/settings");
  expect(box().value).toBe("Oi");
});

test("a rejected request leads to the settings, but an overload does not", async () => {
  const { stream } = await ask();
  stream.send("error", { code: "rejected", detail: "…" });
  await screen.findByRole("link", { name: "Abrir Configurações" });
  cleanup();

  const second = await ask();
  second.stream.send("error", { code: "unavailable", detail: "…" });
  await screen.findByRole("alert");
  expect(screen.queryByRole("link", { name: "Abrir Configurações" })).toBeNull();
});

test("an old conversation needs the key of its own model", async () => {
  mockApi({ keys: ["anthropic"] });
  // the agent uses Claude now, but this conversation started with ChatGPT
  render(<Chat agent={agent} initial={{ ...conversationWith(), model: "gpt-6-luna" }} />);

  expect(await screen.findByText(/Este modelo é da OpenAI/)).toBeTruthy();
});

test("a saved answer needs nothing else from the server", async () => {
  const { api, stream } = await ask();
  api.networkError(); // asking again could fail, and then the question would be sent twice

  stream.send("done", reply);

  await screen.findByText("Olá, tudo bem?");
  expect(api.calls()).toHaveLength(2);
  expect(screen.queryByRole("alert")).toBeNull();
  expect(box().value).toBe("");
});

test("does not mistake a question sent from another tab for this one", async () => {
  const { api } = await ask();
  const other = conversationWith({ ...question, text: "De outra aba" }, partial);
  for (let i = 0; i < 4; i++) api.answer(other);

  await userEvent.click(button("Parar"));

  await waitFor(() => expect(box().value).toBe("Oi"), { timeout: 3000 });
});

test("keeps what the person was typing when an answer fails", async () => {
  const { stream } = await ask();
  await userEvent.type(box(), "Outra pergunta");

  stream.send("error", { code: "rejected", detail: "…" });

  await screen.findByRole("alert");
  expect(box().value).toBe("Outra pergunta");
});

test("leaving the page stops the model, and coming back shows what was saved", async () => {
  const { api, view } = await ask();
  api.answer(conversationWith(question, partial));

  // Next.js does the same when the person opens another page: hides this one, keeping its state
  view.rerender(
    <Activity mode="hidden">
      <Chat agent={agent} />
    </Activity>,
  );
  expect(api.signal(1)?.aborted).toBe(true);
  await waitFor(() => expect(api.calls()).toHaveLength(3));
  view.rerender(
    <Activity mode="visible">
      <Chat agent={agent} />
    </Activity>,
  );

  await screen.findByText("Resposta interrompida.");
});

test("after saving a new version, a new conversation is needed to test it", async () => {
  const { api, view } = await askAndFinish();

  view.rerender(
    <Activity mode="visible">
      <Chat agent={agentAt(2, "Alegre")} />
    </Activity>,
  );
  expect(screen.getByText(/já está na versão 2/)).toBeTruthy();
  expect(screen.getByText("Conversando com a versão 1.")).toBeTruthy();

  await userEvent.click(button("Nova conversa"));
  expect(screen.queryByText("Olá, tudo bem?")).toBeNull();
  expect(screen.queryByText(/já está na versão/)).toBeNull();

  api.answer({ ...conversationWith(), id: "c2", agent_version: 2 }, 201);
  openStreams.push(api.stream());
  await userEvent.type(box(), "Oi{Enter}");
  await waitFor(() => expect(api.calls().at(-1)?.path).toBe("/conversations/c2/messages"));
});

test("an archived agent does not talk", () => {
  render(<Chat agent={{ ...agent, archived_at: "2026-12-23T12:00:00Z" }} />);

  expect(box().disabled).toBe(true);
  expect(screen.getByText(/Restaure o agente/)).toBeTruthy();
});

test("shows what a model writes as text, never as HTML", async () => {
  const { stream } = await ask();
  const html = "<img src=x onerror=alert(1)>";
  stream.send("done", { ...reply, text: html });

  expect(await screen.findByText(html)).toBeTruthy();
  expect(document.querySelector("img")).toBeNull();
});

test("describes the numbers of an answer", () => {
  expect(describeMetrics(reply)).toBe(
    "Claude Haiku 5.5 · 2,3 s (primeiro texto em 0,9 s) · 1.200 → 30 tokens · US$\u00a00,000135",
  );
  expect(describeMetrics({ ...reply, output_tokens: null, cost_usd: null })).toMatch(
    /1\.200 → \? tokens · custo desconhecido$/,
  );
});
