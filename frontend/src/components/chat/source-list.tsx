import type { Source } from "@/lib/chat";
import { describePlace } from "@/lib/citations";

/** The excerpts that the answer cites, exactly as the agent read them. */
export function SourceList({
  sources,
  ref,
}: {
  sources: Source[];
  ref?: React.Ref<HTMLOListElement>;
}) {
  if (sources.length === 0) return null;
  return (
    <section aria-label="Fontes" className="max-w-[85%] space-y-1 text-xs">
      <p className="font-medium">Fontes</p>
      <ol ref={ref} className="space-y-1">
        {sources.map((source, index) => (
          <li key={source.number}>
            <details className="rounded-lg border px-2.5 py-1.5">
              <summary className="cursor-pointer break-words">
                <span className="font-medium">
                  {index + 1}. {source.document_name}
                </span>{" "}
                <span className="text-muted-foreground">{describePlace(source)}</span>
              </summary>
              {/* As plain text: the content of a file is not trusted */}
              <p className="mt-1.5 max-h-60 overflow-y-auto break-words whitespace-pre-wrap text-muted-foreground">
                {source.text}
              </p>
            </details>
          </li>
        ))}
      </ol>
    </section>
  );
}
