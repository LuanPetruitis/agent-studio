import { expect, test } from "vitest";

import { describeSaveError, toDraft } from "@/lib/agents";
import { ApiError } from "@/lib/api";
import { agent, validationError } from "@/test-helpers";

const draft = toDraft(agent);

test.each([
  ["string_too_long", { max_length: 500 }, "Use no máximo 500 caracteres."],
  ["string_too_short", { min_length: 1 }, "Preencha este campo."],
  ["string_pattern_mismatch", { pattern: "\\S" }, "Preencha este campo."],
  ["greater_than_equal", { ge: 1024 }, "Use no mínimo 1024."],
  ["less_than_equal", { le: 64000 }, "Use no máximo 64000."],
  ["int_type", undefined, "Digite um número inteiro."],
  ["int_from_float", undefined, "Digite um número inteiro."],
  ["something_new", undefined, "Valor inválido."],
])("explains the rule %s", (type, ctx, sentence) => {
  const error = new ApiError(422, validationError({ field: "tone", type, ctx }));

  expect(describeSaveError(error, draft)).toEqual({ kind: "fields", fields: { tone: sentence } });
});

test("an invalid field that is not on the screen becomes a general message", () => {
  const error = new ApiError(422, validationError({ field: "base_version", type: "missing" }));

  expect(describeSaveError(error, draft).kind).toBe("other");
});

test("only a conflict of versions is a conflict", () => {
  expect(describeSaveError(new ApiError(409, { current_version: 7 }), draft)).toEqual({
    kind: "conflict",
    currentVersion: 7,
  });
  expect(describeSaveError(new ApiError(409, { detail: "Other" }), draft).kind).toBe("other");
});

test("an error page that is not JSON does not break the screen", () => {
  expect(describeSaveError(new ApiError(502, null), draft).kind).toBe("other");
});
