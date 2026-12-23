import { type AgentConfig, changedFields, CONFIG_LABELS, describeValue } from "@/lib/agents";
import { type DiffPart, diffText } from "@/lib/diff";

const LONG_TEXTS = new Set<keyof AgentConfig>(["goal", "tone", "welcome_message", "system_prompt"]);

export function VersionDiff({
  title,
  before,
  after,
}: {
  title: string;
  before: AgentConfig;
  after: AgentConfig;
}) {
  return (
    <section className="space-y-2" aria-label={title}>
      <h3 className="text-sm font-medium">{title}</h3>
      <dl className="space-y-2 text-sm">
        {changedFields(before, after).map((field) => {
          const [from, to] = [describeValue(field, before), describeValue(field, after)];
          return (
            <div key={field} className="rounded-md bg-muted p-2">
              <dt className="text-muted-foreground">{CONFIG_LABELS[field]}</dt>
              <dd className="break-words whitespace-pre-wrap">
                {LONG_TEXTS.has(field) && from && to ? (
                  diffText(from, to).map((part, index) => <Part key={index} part={part} />)
                ) : (
                  <>
                    <Part part={{ kind: "removed", text: from || "(vazio)" }} />{" "}
                    <Part part={{ kind: "added", text: to || "(vazio)" }} />
                  </>
                )}
              </dd>
            </div>
          );
        })}
      </dl>
    </section>
  );
}

const CONTEXT = 120;

/** Removed and added differ by the line, not only by the color, and by a word when read aloud. */
function Part({ part: { kind, text } }: { part: DiffPart }) {
  if (kind === "removed") {
    return (
      <del className="bg-red-500/15 text-red-800 dark:text-red-300">
        <span className="sr-only">Removido: </span>
        {text}
      </del>
    );
  }
  if (kind === "added") {
    return (
      <ins className="bg-green-500/15 text-green-800 dark:text-green-300">
        <span className="sr-only">Adicionado: </span>
        {text}
      </ins>
    );
  }
  // In a long prompt with one changed word, only the text around it matters
  return text.length > 3 * CONTEXT ? `${text.slice(0, CONTEXT)} […] ${text.slice(-CONTEXT)}` : text;
}
