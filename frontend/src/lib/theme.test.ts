import { beforeEach, expect, test, vi } from "vitest";

import { THEME_SCRIPT, toggleTheme } from "@/lib/theme";

const html = document.documentElement;
const isDark = () => html.classList.contains("dark");
let system: { matches: boolean; change: () => void };

/** Opens the page on a computer that uses this theme. */
function open(systemDark: boolean) {
  const listeners: (() => void)[] = [];
  const query = {
    matches: systemDark,
    addEventListener: (_: string, listener: () => void) => listeners.push(listener),
    change: () => listeners.forEach((listener) => listener()),
  };
  system = query;
  vi.stubGlobal("matchMedia", () => query);
  html.className = "font";
  new Function(THEME_SCRIPT)();
}

let storage: Map<string, string>;
let blocked: boolean;

beforeEach(() => {
  storage = new Map();
  blocked = false;
  const access = () => {
    if (blocked) throw new Error("blocked");
    return storage;
  };
  // Node has its own localStorage, which gets in the way of the simulated browser
  vi.stubGlobal("localStorage", {
    getItem: (key: string) => access().get(key) ?? null,
    setItem: (key: string, value: string) => access().set(key, value),
    removeItem: (key: string) => access().delete(key),
  });
});

test("starts with the theme of the system and follows it", () => {
  open(true);
  expect(isDark()).toBe(true);

  system.matches = false;
  system.change();
  expect(isDark()).toBe(false);
  expect(html.classList.contains("font")).toBe(true); // other classes stay
});

test("remembers a choice different from the system", () => {
  open(false);
  toggleTheme();

  open(false);
  expect(isDark()).toBe(true);
  system.change();
  expect(isDark()).toBe(true);
});

test("choosing the theme of the system again goes back to following it", () => {
  open(false);
  toggleTheme();
  toggleTheme();

  system.matches = true;
  system.change();
  expect(isDark()).toBe(true);
});

test("works when the browser blocks the storage", () => {
  blocked = true;

  open(false);
  toggleTheme();

  expect(isDark()).toBe(true);
});
