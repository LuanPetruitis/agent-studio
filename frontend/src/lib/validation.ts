import type { ApiError } from "@/lib/api";

export type ValidationIssue = {
  type: string;
  loc: (string | number)[];
  ctx?: Record<string, unknown>;
};

/** The backend owns the rules and says which one failed. Here it only becomes a sentence. */
export function describeIssue({ type, ctx }: ValidationIssue): string {
  switch (type) {
    case "string_too_long":
    case "too_long":
      return `Use no máximo ${ctx?.max_length} caracteres.`;
    case "string_too_short":
    case "too_short":
      return Number(ctx?.min_length) > 1
        ? `Use no mínimo ${ctx?.min_length} caracteres.`
        : "Preencha este campo.";
    case "string_pattern_mismatch":
      return "Preencha este campo.";
    case "greater_than_equal":
      return `Use no mínimo ${ctx?.ge}.`;
    case "less_than_equal":
      return `Use no máximo ${ctx?.le}.`;
    case "int_type":
    case "int_parsing":
    case "int_from_float":
      return "Digite um número inteiro.";
    default:
      return "Valor inválido.";
  }
}

/** A sentence for each refused field. null when the error is not about the fields on the screen. */
export function describeFields<Field extends string>(
  error: ApiError,
  onScreen: Field[],
): Partial<Record<Field, string>> | null {
  const detail = (error.body as { detail?: unknown } | null)?.detail;
  if (error.status !== 422 || !Array.isArray(detail)) return null;

  const fields: Partial<Record<Field, string>> = {};
  for (const issue of detail as ValidationIssue[]) {
    const field = onScreen.find((name) => name === issue.loc.at(-1));
    if (field) fields[field] = describeIssue(issue);
  }
  return Object.keys(fields).length > 0 ? fields : null;
}
