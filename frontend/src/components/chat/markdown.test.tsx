import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";

import { ModelText } from "@/components/chat/markdown";
import { Bubble } from "@/components/chat/message-bubble";

afterEach(cleanup);

test("formats what models usually write", () => {
  render(<ModelText text={"O limite é **90 dias**.\n\n- um\n- dois\n\n| a | b |\n|---|---|\n| 1 | 2 |"} />);

  expect(screen.getByText("90 dias").tagName).toBe("STRONG");
  expect(screen.getAllByRole("listitem")).toHaveLength(2);
  expect(screen.getByRole("table")).toBeTruthy();
});

test("an incomplete text, in the middle of the answer, does not break", () => {
  render(<ModelText text={"Veja:\n\n```py\nprint(1"} />);

  expect(screen.getByText("print(1").tagName).toBe("CODE");
});

test("never loads an image, which could send the conversation to another site", () => {
  const { container } = render(<ModelText text="![foto](https://evil.test/?q=segredo)" />);

  expect(container.innerHTML).not.toContain("evil.test");
  expect(container.textContent).toContain("[imagem: foto]");
});

test("does not run HTML nor dangerous links", () => {
  const { container } = render(
    <ModelText text={"<img src=x onerror=alert(1)>\n\n[clique](javascript:alert(1))"} />,
  );

  expect(container.querySelector("img")).toBeNull();
  expect(container.querySelector("a")?.getAttribute("href") ?? "").not.toContain("javascript");
});

test("links show their address and open outside the app", () => {
  render(<ModelText text="[site](https://example.com/a)" />);

  const link = screen.getByRole("link", { name: "site" });
  expect(link.getAttribute("title")).toBe("https://example.com/a");
  expect(link.getAttribute("target")).toBe("_blank");
  expect(link.getAttribute("rel")).toContain("noopener");
});

test("titles in an answer stay out of the outline of the page", () => {
  render(<ModelText text="# Título" />);

  expect(screen.queryByRole("heading")).toBeNull();
});

test("what the person wrote is not formatted", () => {
  render(<Bubble role="user" text="use **isto**" />);

  expect(screen.getByText("use **isto**")).toBeTruthy();
});
