import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { NavLinks } from "@/components/shell/nav-links";

const address = vi.hoisted(() => ({ pathname: "/" }));
vi.mock("next/navigation", () => ({ usePathname: () => address.pathname }));
afterEach(cleanup);

test.each([
  ["/", "Agentes"],
  ["/agents/new", "Agentes"],
  ["/agents/a1", "Agentes"],
  ["/agents/a1/chat", "Conversas"],
  ["/conversations", "Conversas"],
  ["/conversations/c1", "Conversas"],
  ["/status", "Status"],
  ["/settings", "Configurações"],
])("in %s, only %s is marked", (pathname, label) => {
  address.pathname = pathname;
  render(<NavLinks />);

  const marked = screen.getAllByRole("link").filter((link) => link.hasAttribute("aria-current"));
  expect(marked.map((link) => link.textContent)).toEqual([label]);
});
