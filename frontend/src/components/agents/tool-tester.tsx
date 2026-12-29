import { type SubmitEvent, useId, useState } from "react";

import { Field } from "@/components/form-field";
import { Notice } from "@/components/notice";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import {
  describeToolError,
  OUTCOMES,
  testTool,
  type Tool,
  type ToolParameter,
  type ToolResult,
} from "@/lib/tools";

/** Here the person does the part of the model: fills in the values and reads the answer. */
export function ToolTester({ agentId, tool }: { agentId: string; tool: Tool }) {
  const [values, setValues] = useState<Record<string, string>>({});
  const [calling, setCalling] = useState(false);
  const [result, setResult] = useState<ToolResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const prefix = useId();

  async function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (calling) return;
    setCalling(true);
    setResult(null);
    setError(null);
    try {
      setResult(await testTool(agentId, tool, values));
    } catch (caught) {
      setError(describeToolError(caught));
    } finally {
      setCalling(false);
    }
  }

  return (
    <div className="space-y-3 rounded-lg border bg-muted/30 p-3">
      <p className="text-muted-foreground">
        Faz a chamada de verdade, com o token salvo e sem gastar com nenhum modelo.
      </p>
      <form onSubmit={submit} noValidate autoComplete="off" aria-label={`Teste de ${tool.name}`}>
        <fieldset disabled={calling} className="min-w-0 space-y-3">
          {tool.parameters.map((parameter, index) => (
            <Field
              key={parameter.name}
              id={`${prefix}-${index}`}
              label={`${parameter.name}${parameter.required ? "" : " (opcional)"}`}
              hint={parameter.description}
            >
              <ValueInput
                id={`${prefix}-${index}`}
                parameter={parameter}
                value={values[parameter.name] ?? ""}
                onChange={(value) =>
                  setValues((current) => ({ ...current, [parameter.name]: value }))
                }
              />
            </Field>
          ))}
          <Button type="submit" size="sm">
            {calling ? "Chamando…" : "Chamar agora"}
          </Button>
        </fieldset>
      </form>

      {error && <Notice>{error}</Notice>}
      {result && (
        <div role="status" className="space-y-2">
          <p className="flex flex-wrap items-center gap-2">
            <Badge variant={result.outcome === "ok" ? "default" : "destructive"}>
              {result.outcome === "ok" ? "Sucesso" : "Falha"}
            </Badge>
            <span>{OUTCOMES[result.outcome]}.</span>
            <span className="text-muted-foreground">
              {result.status !== null && `HTTP ${result.status} · `}
              {result.duration_ms.toLocaleString("pt-BR")} ms
            </span>
          </p>
          <div>
            <p className="mb-1 text-xs text-muted-foreground">
              O que o modelo vai ler
              {result.truncated && " (a resposta era maior e foi cortada aqui)"}:
            </p>
            {/* As plain text: the answer of an outside API is not trusted */}
            <p
              tabIndex={0}
              role="region"
              aria-label="Resposta da chamada"
              className="max-h-72 overflow-y-auto rounded-lg bg-muted p-3 font-mono text-xs break-all whitespace-pre-wrap"
            >
              {result.text || "(resposta vazia)"}
            </p>
          </div>
        </div>
      )}

      <details>
        <summary className="cursor-pointer text-muted-foreground">
          Ver o que o modelo sabe sobre esta ferramenta
        </summary>
        <pre className="mt-2 overflow-x-auto rounded-lg bg-muted p-3 text-xs">
          {JSON.stringify(tool.definition, null, 2)}
        </pre>
      </details>
    </div>
  );
}

function ValueInput({
  id,
  parameter: { type, choices },
  value,
  onChange,
}: {
  id: string;
  parameter: ToolParameter;
  value: string;
  onChange: (value: string) => void;
}) {
  const props = { id, value, "aria-describedby": `${id}-help` };
  const options =
    type === "boolean"
      ? [
          ["true", "Sim"],
          ["false", "Não"],
        ]
      : choices?.map((choice) => [choice, choice]);
  if (options) {
    return (
      <NativeSelect
        {...props}
        className="w-full"
        onChange={(event) => onChange(event.target.value)}
      >
        <NativeSelectOption value="">Não preencher</NativeSelectOption>
        {options.map(([option, label]) => (
          <NativeSelectOption key={option} value={option}>
            {label}
          </NativeSelectOption>
        ))}
      </NativeSelect>
    );
  }
  return (
    <Input
      {...props}
      type={type === "date" ? "date" : "text"}
      inputMode={type === "integer" ? "numeric" : type === "number" ? "decimal" : undefined}
      onChange={(event) => onChange(event.target.value)}
    />
  );
}
