export type DiffPart = { kind: "same" | "removed" | "added"; text: string };

// The table below has one cell per pair of tokens: this keeps it under 16 MB
const MAX_CELLS = 4_000_000;

const words = (text: string) => text.match(/\s+|[^\s]+/g) ?? [];
const lines = (text: string) => text.match(/[^\n]*\n|[^\n]+/g) ?? [];

/** What to remove from `before` and add to it to get `after`, word by word when possible. */
export function diffText(before: string, after: string): DiffPart[] {
  return diffTokens(words(before), words(after)) ?? diffTokens(lines(before), lines(after)) ?? [
    { kind: "removed", text: before },
    { kind: "added", text: after },
  ];
}

/** Returns null when the texts are too different and too long to compare. */
function diffTokens(a: string[], b: string[]): DiffPart[] | null {
  // Most edits change a small part: skipping what is equal at both ends makes them cheap
  let start = 0;
  while (start < a.length && start < b.length && a[start] === b[start]) start++;
  let end = 0;
  while (
    end < a.length - start &&
    end < b.length - start &&
    a[a.length - 1 - end] === b[b.length - 1 - end]
  ) {
    end++;
  }
  const oldTokens = a.slice(start, a.length - end);
  const newTokens = b.slice(start, b.length - end);
  const width = newTokens.length + 1;
  if ((oldTokens.length + 1) * width > MAX_CELLS) return null;

  // common[i, j]: size of the longest sequence shared by what is left from i and from j
  const common = new Uint32Array((oldTokens.length + 1) * width);
  for (let i = oldTokens.length - 1; i >= 0; i--) {
    for (let j = newTokens.length - 1; j >= 0; j--) {
      common[i * width + j] =
        oldTokens[i] === newTokens[j]
          ? common[(i + 1) * width + j + 1] + 1
          : Math.max(common[(i + 1) * width + j], common[i * width + j + 1]);
    }
  }

  const parts: DiffPart[] = [];
  const push = (kind: DiffPart["kind"], text: string) => {
    if (text === "") return;
    const last = parts.at(-1);
    if (last?.kind === kind) last.text += text;
    else parts.push({ kind, text });
  };

  push("same", a.slice(0, start).join(""));
  let i = 0;
  let j = 0;
  while (i < oldTokens.length || j < newTokens.length) {
    if (i < oldTokens.length && j < newTokens.length && oldTokens[i] === newTokens[j]) {
      push("same", oldTokens[i]);
      i++;
      j++;
    } else if (
      j === newTokens.length ||
      (i < oldTokens.length && common[(i + 1) * width + j] >= common[i * width + j + 1])
    ) {
      push("removed", oldTokens[i++]);
    } else {
      push("added", newTokens[j++]);
    }
  }
  push("same", a.slice(a.length - end).join(""));
  return parts;
}
