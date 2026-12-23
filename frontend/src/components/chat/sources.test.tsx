import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test } from "vitest";

import { Bubble, MessageBubble } from "@/components/chat/message-bubble";
import type { Source } from "@/lib/chat";
import { describePlace } from "@/lib/citations";
import { reply } from "@/test-helpers";

afterEach(cleanup);

const source = (number: number, name: string, changes: Partial<Source> = {}): Source => ({
  number,
  document_id: `d${number}`,
  document_name: name,
  text: `Trecho de ${name}`,
  headings: [],
  first_page: null,
  last_page: null,
  ...changes,
});

const cites = (container: HTMLElement) =>
  [...container.querySelectorAll("sup button")].map((cite) => cite.getAttribute("aria-label"));

test("the citations are numbered in the order of the text, like the list", () => {
  const { container } = render(
    <MessageBubble
      message={{
        ...reply,
        text: "**Pode** [[7]]. É grátis [[3, 7]].",
        sources: [source(7, "regras.pdf"), source(3, "preços.md")],
      }}
    />,
  );

  expect(cites(container)).toEqual(["Ver fonte 1", "Ver fonte 2", "Ver fonte 1"]);
  expect(container.textContent).not.toContain("[[");
  const items = within(screen.getByRole("region", { name: "Fontes" })).getAllByRole("listitem");
  expect(items.map((item) => item.querySelector("summary")?.textContent?.trim())).toEqual([
    "1. regras.pdf",
    "2. preços.md",
  ]);
});

test("an excerpt opens and is shown as it is, without formatting", async () => {
  const text = "**não** ![x](https://evil.test/a)";
  const { container } = render(
    <MessageBubble
      message={{ ...reply, text: "Sim [[1]]", sources: [source(1, "a.md", { text })] }}
    />,
  );

  await userEvent.click(screen.getByText("1. a.md"));

  expect(container.querySelector("details")?.open).toBe(true);
  expect(screen.getByText(text)).toBeTruthy();
});

test("clicking on a number opens its excerpt, only in that answer", async () => {
  const sources = [source(7, "regras.pdf"), source(3, "preços.md")];
  const message = { ...reply, text: "Pode [[7]]. Grátis [[3]].", sources };
  const { container } = render(
    <>
      <MessageBubble message={message} />
      <MessageBubble message={message} />
    </>,
  );

  await userEvent.click(screen.getAllByRole("button", { name: "Ver fonte 2" })[1]);

  const details = [...container.querySelectorAll("details")];
  expect(details.map(({ open }) => open)).toEqual([false, false, false, true]);
  expect(document.activeElement).toBe(details[3].querySelector("summary"));
});

test("code and answers without sources keep their brackets", () => {
  const { container } = render(
    <MessageBubble
      message={{ ...reply, text: "Use `x[[1]]` [[1]]", sources: [source(1, "a.md")] }}
    />,
  );
  expect(container.querySelector("code")?.textContent).toBe("x[[1]]");
  expect(cites(container)).toEqual(["Ver fonte 1"]);
  cleanup();

  render(<MessageBubble message={{ ...reply, text: "No bash, [[1]]" }} />);
  expect(screen.getByText("No bash, [[1]]")).toBeTruthy();
  expect(screen.queryByText("Fontes")).toBeNull();
});

test.each(["Sim [[1]] e", "Sim [[1]] e [", "Sim [[1]] e [[", "Sim [[1]] e [[2, ", "Sim e [[2]"])(
  "markers never appear while the answer is written: %s",
  (text) => {
    const { container } = render(<Bubble role="assistant" text={text} writing />);

    expect(container.textContent?.trim()).toBe("Sim e");
  },
);

test("the place has pages and titles, when they exist", () => {
  expect(describePlace(source(1, "a", { first_page: 3, last_page: 3 }))).toBe("p. 3");
  expect(
    describePlace(source(1, "a", { first_page: 3, last_page: 4, headings: ["Regras", "Animais"] })),
  ).toBe("p. 3 a 4 · Regras › Animais");
  expect(describePlace(source(1, "a"))).toBe("");
});
