import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { AllConversations } from "@/components/conversations/all-conversations";
import {
  ConversationScreen,
  NewConversationScreen,
} from "@/components/conversations/conversation-screen";
import {
  agent,
  conversationWith,
  listed,
  mockRoutes,
  question,
  reply,
  summary,
} from "@/test-helpers";

const router = vi.hoisted(() => ({ bfcacheId: "1" }));
vi.mock("next/navigation", () => ({ useRouter: () => router }));

beforeEach(() => {
  router.bfcacheId = "1";
});
afterEach(cleanup);

const saved = conversationWith(question, reply);
const stream = () =>
  new Response(`event: done\ndata: ${JSON.stringify(reply)}\n\n`, {
    headers: { "content-type": "text/event-stream" },
  });
const link = (name: string | RegExp) => screen.getByRole<HTMLAnchorElement>("link", { name });
const box = () => screen.getByLabelText<HTMLTextAreaElement>("Mensagem");

const LISTS = {
  "GET /agents?archived=false": [summary],
  "GET /agents?archived=true": [{ ...summary, id: "a2", name: "Léo", archived_at: "2026-01-01" }],
};

test("lists the conversations of every agent and links to each one", async () => {
  mockRoutes({ ...LISTS, "GET /conversations": [listed("c1", "Onde está meu pedido?")] });
  render(<AllConversations />);

  const item = await screen.findByRole("link", { name: /Onde está meu pedido/ });
  expect(item.getAttribute("href")).toBe("/conversations/c1");
  expect(item.textContent).toContain("Bia · ");
  expect(screen.queryByRole("link", { name: "Nova conversa" })).toBeNull();
});

test("filters by agent and can start a new conversation with it", async () => {
  let answer!: (value: unknown) => void;
  mockRoutes({
    ...LISTS,
    "GET /conversations": [listed("c1", "Primeira"), listed("c9", "De outro", "Ana")],
    "GET /conversations?agent_id=a1": new Promise((resolve) => (answer = resolve)),
    "GET /conversations?agent_id=a2": [],
  });
  render(<AllConversations />);
  await screen.findByText("De outro");
  await screen.findByRole("option", { name: "Bia" });

  await userEvent.selectOptions(screen.getByLabelText("Agente"), "Bia");
  expect(screen.getByText("Carregando conversas…")).toBeTruthy();
  expect(screen.queryByText("De outro")).toBeNull(); // not even while the new list loads
  answer([listed("c1", "Primeira")]);
  await screen.findByText("Primeira");
  expect(link("Nova conversa").getAttribute("href")).toBe("/agents/a1/chat");

  await userEvent.selectOptions(screen.getByLabelText("Agente"), "Léo (arquivado)");
  await screen.findByText(/Nenhuma conversa ainda/);
  expect(screen.queryByRole("link", { name: "Nova conversa" })).toBeNull();
});

test("recovers when the list fails", async () => {
  const api = mockRoutes({ ...LISTS });
  render(<AllConversations />);
  const again = await screen.findByRole("button", { name: "Tentar de novo" });

  api.routes["GET /conversations"] = [listed("c1", "Voltou")];
  await userEvent.click(again);

  await screen.findByText("Voltou");
});

test("opens an old conversation with the others beside it, and continues it", async () => {
  const api = mockRoutes({
    "GET /conversations/c1": saved,
    "GET /agents/a1": agent,
    "GET /conversations?agent_id=a1": [listed("c1", "Oi"), listed("c2", "Outra conversa")],
    "POST /conversations/c1/messages": stream(),
  });
  render(<ConversationScreen target={{ conversationId: "c1" }} />);

  await screen.findByText("Olá, tudo bem?");
  const others = within(screen.getByRole("complementary", { name: "Conversas com Bia" }));
  const current = await others.findByRole("link", { name: /^Oi/ });
  expect(current.getAttribute("aria-current")).toBe("page");
  const other = others.getByRole("link", { name: /Outra conversa/ });
  expect(other.getAttribute("href")).toBe("/conversations/c2");
  expect(other.getAttribute("aria-current")).toBeNull();
  expect(link("Nova conversa").getAttribute("href")).toBe("/agents/a1/chat");

  const more = { ...question, id: "m3", text: "E depois?" };
  api.routes["GET /conversations/c1"] = conversationWith(question, reply, more, {
    ...reply,
    id: "m4",
    text: "Depois, nada.",
  });
  await userEvent.type(box(), "E depois?{Enter}");

  await screen.findByText("Depois, nada.");
  expect(api.calls).toContain("POST /conversations/c1/messages");
  expect(api.calls).not.toContain("POST /agents/a1/conversations");
});

test("a new conversation enters the list after the first answer", async () => {
  const api = mockRoutes({
    "GET /agents/a1": agent,
    "GET /conversations?agent_id=a1": [],
    "POST /agents/a1/conversations": conversationWith(),
    "POST /conversations/c1/messages": stream(),
    "GET /conversations/c1": saved,
  });
  render(<NewConversationScreen agentId="a1" />);
  await screen.findByText("Esta será a primeira conversa.");
  expect(api.calls).not.toContain("POST /agents/a1/conversations");

  api.routes["GET /conversations?agent_id=a1"] = [listed("c1", "Oi")];
  await userEvent.type(box(), "Oi{Enter}");

  const item = await screen.findByRole("link", { name: /^Oi/ });
  expect(item.getAttribute("aria-current")).toBe("page");

  await userEvent.click(screen.getByRole("button", { name: "Nova conversa" }));
  expect(screen.queryByText("Olá, tudo bem?")).toBeNull();
  expect(link(/^Oi/).getAttribute("aria-current")).toBeNull();
});

test("opening a new conversation again starts from zero", async () => {
  mockRoutes({ "GET /agents/a1": agent, "GET /conversations?agent_id=a1": [] });
  const { rerender } = render(<NewConversationScreen agentId="a1" />);
  await userEvent.type(await screen.findByLabelText("Mensagem"), "rascunho");

  router.bfcacheId = "2"; // what Next.js does when a link opens the page
  rerender(<NewConversationScreen agentId="a1" />);

  await waitFor(() => expect(box().value).toBe(""));
});

test("an unknown conversation has a way back", async () => {
  mockRoutes({
    "GET /conversations/nope": Response.json({ detail: "…" }, { status: 422 }),
  });
  render(<ConversationScreen target={{ conversationId: "nope" }} />);

  await screen.findByText("Conversa não encontrada.");
  expect(link("Todas as conversas").getAttribute("href")).toBe("/conversations");
});

test("recovers when the conversation fails to load", async () => {
  const api = mockRoutes({ "GET /agents/a1": agent, "GET /conversations?agent_id=a1": [] });
  render(<ConversationScreen target={{ conversationId: "c1" }} />);
  const again = await screen.findByRole("button", { name: "Tentar de novo" });

  api.routes["GET /conversations/c1"] = saved;
  await userEvent.click(again);

  await screen.findByText("Olá, tudo bem?");
});
