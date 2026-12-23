import Markdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";

import type { Source } from "@/lib/chat";
import { numberSources, remarkCitations } from "@/lib/citations";

/**
 * What a model writes is not trusted. The library never runs HTML and removes links such as
 * javascript:. Images are our part: the browser would open their address by itself, and a
 * malicious document could make the model put the conversation in that address.
 */
const components: Components = {
  img: ({ alt }) => <span>[imagem: {alt || "sem descrição"}]</span>,
  a: ({ href, children }) => (
    // title: the person sees where the link goes before clicking
    <a
      href={href}
      title={href}
      target="_blank"
      rel="noopener noreferrer nofollow"
      className="underline underline-offset-2"
    >
      {children}
    </a>
  ),
  cite: ({ children }) => (
    <sup className="mx-0.5 rounded bg-background px-1 py-0.5 text-[0.7em] font-medium">
      <span className="sr-only">fonte </span>
      {children}
    </sup>
  ),
  table: ({ children }) => (
    <div className="overflow-x-auto">
      <table className="w-full text-left [&_td]:border-t [&_td]:p-1.5 [&_th]:p-1.5">{children}</table>
    </div>
  ),
  pre: ({ children }) => (
    <pre className="overflow-x-auto rounded-lg bg-background p-3 text-xs">{children}</pre>
  ),
  code: ({ children }) => <code className="font-mono text-[0.9em]">{children}</code>,
  // Titles inside a message must not enter the outline of the page
  h1: ({ children }) => <p className="font-semibold">{children}</p>,
  h2: ({ children }) => <p className="font-semibold">{children}</p>,
  h3: ({ children }) => <p className="font-semibold">{children}</p>,
  h4: ({ children }) => <p className="font-semibold">{children}</p>,
  h5: ({ children }) => <p className="font-semibold">{children}</p>,
  h6: ({ children }) => <p className="font-semibold">{children}</p>,
};

/** With sources, [[1]] becomes the number of one of them. Without, the text stays as it is. */
export function ModelText({ text, sources }: { text: string; sources?: Source[] }) {
  const plugins = sources ? [remarkGfm, remarkCitations(numberSources(sources))] : [remarkGfm];
  return (
    <div className="space-y-2 [&_blockquote]:border-l-2 [&_blockquote]:pl-3 [&_ol]:list-decimal [&_ol]:pl-5 [&_strong]:font-semibold [&_ul]:list-disc [&_ul]:pl-5">
      <Markdown remarkPlugins={plugins} components={components}>
        {text}
      </Markdown>
    </div>
  );
}
