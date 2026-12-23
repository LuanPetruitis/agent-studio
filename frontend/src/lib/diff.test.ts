import { expect, test } from "vitest";

import { type DiffPart, diffText } from "@/lib/diff";

const without = (kind: DiffPart["kind"], parts: DiffPart[]) =>
  parts
    .filter((part) => part.kind !== kind)
    .map((part) => part.text)
    .join("");

test("shows only the words that changed", () => {
  expect(diffText("Seja formal e breve.", "Seja alegre e breve.")).toEqual([
    { kind: "same", text: "Seja " },
    { kind: "removed", text: "formal" },
    { kind: "added", text: "alegre" },
    { kind: "same", text: " e breve." },
  ]);
});

test("finds a line added in the middle", () => {
  expect(diffText("Um.\nTrês.", "Um.\nDois.\nTrês.")).toEqual([
    { kind: "same", text: "Um.\n" },
    { kind: "added", text: "Dois.\n" },
    { kind: "same", text: "Três." },
  ]);
});

test("equal texts have no change, and empty texts have no parts", () => {
  expect(diffText("Igual.", "Igual.")).toEqual([{ kind: "same", text: "Igual." }]);
  expect(diffText("", "")).toEqual([]);
});

test("always rebuilds both texts, whatever they are", () => {
  // Fixed seed: a failure repeats in every run
  let seed = 7;
  const random = (limit: number) => (seed = (seed * 48271) % 2147483647) % limit;
  const vocabulary = ["a", "b", "ção", " ", "  ", "\n", "\n\n", "🙂"];
  const text = () =>
    Array.from({ length: random(30) }, () => vocabulary[random(vocabulary.length)]).join("");

  for (let i = 0; i < 500; i++) {
    const [before, after] = [text(), text()];
    const parts = diffText(before, after);
    expect(without("added", parts)).toBe(before);
    expect(without("removed", parts)).toBe(after);
  }
});

test("compares the longest prompts allowed without freezing the page", () => {
  const long = (word: string) => `${word} `.repeat(50_000 / (word.length + 1));
  const byLine = Array.from({ length: 1000 }, (_, i) => `Regra ${i} do agente, com seu texto.\n`);
  const edited = byLine.map((line, i) => (i % 2 ? line : `Nova ${line}`));
  const start = performance.now();

  const different = diffText(long("abc"), long("xyz"));
  const lines = diffText(byLine.join(""), edited.join(""));

  expect(performance.now() - start).toBeLessThan(2000);
  expect(different.map((part) => part.kind)).toEqual(["removed", "added"]);
  expect(without("added", lines)).toBe(byLine.join(""));
  expect(lines.some((part) => part.kind === "same")).toBe(true); // line by line, not all at once
});
