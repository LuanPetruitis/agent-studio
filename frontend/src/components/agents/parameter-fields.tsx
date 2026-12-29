import { useId } from "react";

import { Field } from "@/components/form-field";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Textarea } from "@/components/ui/textarea";
import type { ParameterDraft, ParameterKind } from "@/lib/tools";

const KINDS: Record<ParameterKind, string> = {
  string: "Texto",
  choice: "Lista de opções",
  date: "Data",
  integer: "Número inteiro",
  number: "Número com casas decimais",
  boolean: "Sim ou não",
};

type FieldName = "name" | "description" | "type" | "choices";

type Props = {
  number: number;
  parameter: ParameterDraft;
  /** Between braces in the path, so it can never be missing. */
  inPath: boolean;
  errorOf: (field: FieldName) => string | undefined;
  onChange: (changes: Partial<ParameterDraft>) => void;
  onRemove: () => void;
};

export function ParameterFields({ number, parameter, inPath, errorOf, onChange, onRemove }: Props) {
  const prefix = useId();
  const control = (field: FieldName) => ({
    id: `${prefix}-${field}`,
    "aria-invalid": errorOf(field) !== undefined,
    "aria-describedby": `${prefix}-${field}-help`,
  });

  return (
    <div
      role="group"
      aria-label={`Parâmetro ${number}`}
      className="space-y-3 rounded-lg border bg-muted/30 p-3"
    >
      <div className="grid gap-3 sm:grid-cols-2">
        <Field
          id={`${prefix}-name`}
          label="Nome"
          hint="Igual ao da documentação da API."
          error={errorOf("name")}
        >
          <Input
            {...control("name")}
            spellCheck={false}
            value={parameter.name}
            placeholder="check_in"
            onChange={(event) => onChange({ name: event.target.value })}
          />
        </Field>
        <Field id={`${prefix}-type`} label="Tipo" error={errorOf("type")}>
          <NativeSelect
            {...control("type")}
            className="w-full"
            value={parameter.kind}
            onChange={(event) => onChange({ kind: event.target.value as ParameterKind })}
          >
            {Object.entries(KINDS).map(([value, label]) => (
              <NativeSelectOption key={value} value={value}>
                {label}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </Field>
      </div>
      <Field
        id={`${prefix}-description`}
        label="O que é"
        hint="O modelo lê isto para saber o que preencher."
        error={errorOf("description")}
      >
        <Input
          {...control("description")}
          value={parameter.description}
          placeholder="Dia da chegada do hóspede"
          onChange={(event) => onChange({ description: event.target.value })}
        />
      </Field>
      {parameter.kind === "choice" && (
        <Field
          id={`${prefix}-choices`}
          label="Opções"
          hint="Uma por linha. O modelo só pode escolher entre elas."
          error={errorOf("choices")}
        >
          <Textarea
            {...control("choices")}
            value={parameter.choices}
            onChange={(event) => onChange({ choices: event.target.value })}
          />
        </Field>
      )}
      <div className="flex items-center justify-between gap-2">
        <label className="flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            className="size-4 accent-primary"
            checked={parameter.required || inPath}
            disabled={inPath}
            onChange={(event) => onChange({ required: event.target.checked })}
          />
          Obrigatório{inPath && " (faz parte do caminho)"}
        </label>
        <Button
          type="button"
          variant="ghost"
          size="sm"
          aria-label={`Remover o parâmetro ${number}`}
          onClick={onRemove}
        >
          Remover
        </Button>
      </div>
    </div>
  );
}
