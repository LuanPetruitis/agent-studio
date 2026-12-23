import { SKIP, visit } from "unist-util-visit";

import type { Source } from "@/lib/chat";

// The agent writes [[1]] or [[1, 2]] after a fact: see docs/decisoes/013
const MARKER = /[ \t]*\[\[([\d,\s]+)\]\]/g;
const UNFINISHED = /[ \t]*\[\[?[\d,\s]*\]?$/;

type Node = { type: string; value?: string; children?: Node[]; data?: object };

/**
 * The model cites the excerpts that it used, such as 7 and 3. For the person they are 1 and 2, in
 * the order in which they appear, which is the order that the server returns.
 */
export function numberSources(sources: Source[]): Map<number, number> {
  return new Map(sources.map((source, index) => [source.number, index + 1]));
}

/**
 * Plugin of react-markdown: turns the markers into <cite> elements. It works on the parsed text,
 * so what is inside code is left alone. Numbers without a source disappear.
 */
export function remarkCitations(shown: Map<number, number>) {
  return () => (tree: Node) => {
    visit(tree as never, "text", (node: Node, index: number | undefined, parent: Node | undefined) => {
      const text = node.value ?? "";
      if (index === undefined || !parent?.children || !text.includes("[[")) return;
      const parts: Node[] = [];
      let end = 0;
      for (const match of text.matchAll(MARKER)) {
        parts.push({ type: "text", value: text.slice(end, match.index) });
        for (const number of match[1].match(/\d+/g) ?? []) {
          const label = shown.get(Number(number));
          if (label !== undefined) parts.push(citation(label));
        }
        end = match.index + match[0].length;
      }
      parts.push({ type: "text", value: text.slice(end) });
      parent.children.splice(index, 1, ...parts);
      return [SKIP, index + parts.length];
    });
  };
}

const citation = (label: number): Node => ({
  type: "citation",
  data: { hName: "cite", hChildren: [{ type: "text", value: String(label) }] },
});

/** While the answer is written, its end may be half of a marker. */
export function hideUnfinishedCitation(text: string): string {
  return text.replace(UNFINISHED, "");
}

/** Where the excerpt is in the document: "p. 3 · Regras › Animais". */
export function describePlace(source: Source): string {
  const { first_page: first, last_page: last } = source;
  const pages = first === null ? "" : first === last ? `p. ${first}` : `p. ${first} a ${last}`;
  return [pages, source.headings.join(" › ")].filter(Boolean).join(" · ");
}
