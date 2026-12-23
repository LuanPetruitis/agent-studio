import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test } from "vitest";

import { AgentList } from "@/components/agents/agent-list";
import { mockApi, summary } from "@/test-helpers";

afterEach(cleanup);

test("shows each agent with its model and version", async () => {
  const api = mockApi();
  api.answer([summary]);

  render(<AgentList />);

  const link = await screen.findByRole("link", { name: "Bia" });
  expect(link.getAttribute("href")).toBe("/agents/a1");
  expect(screen.getByText("Claude Haiku 5.5")).toBeTruthy();
  expect(screen.getByText("versão 3")).toBeTruthy();
});

test("invites to create the first agent", async () => {
  mockApi().answer([]);

  render(<AgentList />);

  const link = await screen.findByRole("link", { name: "Crie um" });
  expect(link.getAttribute("href")).toBe("/agents/new");
});

test("recovers after a failure", async () => {
  const api = mockApi();
  api.networkError();
  api.answer([summary]);
  render(<AgentList />);

  await userEvent.click(await screen.findByRole("button", { name: "Tentar de novo" }));

  expect(await screen.findByText("Bia")).toBeTruthy();
});

test("archives an agent and loads the list again", async () => {
  const api = mockApi();
  api.answer([summary]);
  api.answer({});
  api.answer([]);
  render(<AgentList />);

  await userEvent.click(await screen.findByRole("button", { name: "Arquivar Bia" }));

  await screen.findByText(/Nenhum agente ativo/);
  expect(api.calls()[1]).toMatchObject({ method: "POST", path: "/agents/a1/archive" });
});

test("shows and restores archived agents", async () => {
  const api = mockApi();
  api.answer([]);
  api.answer([{ ...summary, archived_at: "2026-12-23T12:00:00Z" }]);
  api.answer({});
  api.answer([]);
  render(<AgentList />);

  await userEvent.click(screen.getByRole("button", { name: "Arquivados" }));
  await userEvent.click(await screen.findByRole("button", { name: "Restaurar Bia" }));

  await screen.findByText("Nenhum agente arquivado.");
  expect(api.calls().map((call) => call.path)).toEqual([
    "/agents?archived=false",
    "/agents?archived=true",
    "/agents/a1/unarchive",
    "/agents?archived=true",
  ]);
});

test("keeps the list when archiving fails", async () => {
  const api = mockApi();
  api.answer([summary]);
  api.networkError();
  render(<AgentList />);

  await userEvent.click(await screen.findByRole("button", { name: "Arquivar Bia" }));

  expect((await screen.findByRole("alert")).textContent).toMatch(/Não foi possível mover/);
  expect(screen.getByText("Bia")).toBeTruthy();
  await waitFor(() =>
    expect(screen.getByRole<HTMLButtonElement>("button", { name: "Arquivar Bia" }).disabled).toBe(
      false,
    ),
  );
});
