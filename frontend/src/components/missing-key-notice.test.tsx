import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { Activity } from "react";
import { afterEach, expect, test } from "vitest";

import { MissingKeyNotice } from "@/components/missing-key-notice";
import { mockRoutes, savedKeys } from "@/test-helpers";

afterEach(cleanup);

const KEYS = "GET /provider-keys";
const settle = () => new Promise((resolve) => setTimeout(resolve, 20));

test.each([
  ["claude-haiku-5-5", "Anthropic"],
  ["gpt-6-luna", "OpenAI"],
  ["gemini-helium", "Google"],
])("asks for the key of %s and links to the settings", async (model, company) => {
  mockRoutes({ [KEYS]: [] });
  render(<MissingKeyNotice model={model} />);

  expect((await screen.findByRole("status")).textContent).toContain(`da ${company}`);
  expect(screen.getByRole("link").getAttribute("href")).toBe("/settings");
});

test.each([
  ["the key exists", "gpt-6-luna", { [KEYS]: savedKeys("openai") }],
  ["the model is unknown", "future-model", { [KEYS]: [] }],
  ["the list cannot be read", "gpt-6-luna", {}],
])("says nothing when %s", async (_, model, routes) => {
  const { calls } = mockRoutes(routes);
  render(<MissingKeyNotice model={model} />);

  await waitFor(() => expect(calls).toHaveLength(1));
  await settle();
  expect(screen.queryByRole("status")).toBeNull();
});

test("leaves when the user comes back from the settings with a key", async () => {
  const { routes } = mockRoutes({ [KEYS]: [] });
  const page = (mode: "visible" | "hidden") => (
    <Activity mode={mode}>
      <MissingKeyNotice model="gpt-6-luna" />
    </Activity>
  );
  const { rerender } = render(page("visible"));
  await screen.findByRole("status");

  rerender(page("hidden"));
  routes[KEYS] = savedKeys("openai");
  rerender(page("visible"));

  await waitFor(() => expect(screen.queryByRole("status")).toBeNull());
});
