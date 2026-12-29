import { type SubmitEvent, useId, useRef, useState } from "react";

import { ParameterFields } from "@/components/agents/parameter-fields";
import { Field, focusFirstError } from "@/components/form-field";
import { Notice } from "@/components/notice";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import {
  describeSaveToolError,
  findToolProblems,
  type FormProblem,
  newParameter,
  type ParameterDraft,
  placesOf,
  saveToolDraft,
  type Tool,
  type ToolDraft,
  toToolDraft,
} from "@/lib/tools";
import { useUnsavedWarning } from "@/lib/use-unsaved-warning";

const MAX_PARAMETERS = 20;

type Props = {
  agentId: string;
  integrationId: string;
  /** Without it, the form creates a new one. */
  tool?: Tool;
  onSaved: () => void;
  onCancel: () => void;
};

export function ToolForm({ agentId, integrationId, tool, onSaved, onCancel }: Props) {
  const [initial] = useState(() => toToolDraft(tool));
  const [draft, setDraft] = useState(initial);
  const [saving, setSaving] = useState(false);
  const [problem, setProblem] = useState<FormProblem | null>(null);
  const formRef = useRef<HTMLFormElement>(null);
  const prefix = useId();
  const errors = problem?.fields ?? {};
  const places = placesOf(draft.path);

  useUnsavedWarning(JSON.stringify(draft) !== JSON.stringify(initial) && !saving, onCancel);

  const change = (changes: Partial<ToolDraft>) =>
    setDraft((current) => ({ ...current, ...changes }));

  function changeParameters(parameters: ParameterDraft[]) {
    change({ parameters });
    // The errors are kept by position, which may no longer be the same
    if (parameters.length !== draft.parameters.length) setProblem(null);
  }

  async function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (saving) return;
    const fields = findToolProblems(draft);
    if (Object.keys(fields).length > 0) {
      setProblem({ fields });
      focusFirstError(formRef.current);
      return;
    }
    setSaving(true);
    setProblem(null);
    try {
      await saveToolDraft(agentId, integrationId, draft, tool);
      onSaved();
    } catch (error) {
      setProblem(describeSaveToolError(error));
      focusFirstError(formRef.current);
    } finally {
      setSaving(false);
    }
  }

  const control = (field: keyof ToolDraft) => ({
    id: `${prefix}-${field}`,
    "aria-invalid": field in errors,
    "aria-describedby": `${prefix}-${field}-help`,
  });
  const names = draft.parameters.map(({ name }) => name.trim());
  const missing = [...new Set(places)].filter((place) => !names.includes(place));

  return (
    // noValidate: the backend owns the rules, and its errors appear next to each field
    <form
      ref={formRef}
      onSubmit={submit}
      noValidate
      autoComplete="off"
      aria-label={tool ? `Editar ${tool.name}` : "Nova ferramenta"}
    >
      <fieldset disabled={saving} className="min-w-0 space-y-4">
        <Field
          id={`${prefix}-name`}
          label="Nome da ferramenta"
          hint="O modelo escolhe por ele. Diga o que faz, com _ no lugar dos espaços."
          error={errors.name}
        >
          <Input
            {...control("name")}
            spellCheck={false}
            value={draft.name}
            placeholder="consultar_disponibilidade"
            onChange={(event) => change({ name: event.target.value })}
          />
        </Field>
        <Field
          id={`${prefix}-description`}
          label="Quando usar"
          hint="É o texto que mais influencia o modelo. Diga o que a consulta devolve e quando usá-la."
          error={errors.description}
        >
          <Textarea
            {...control("description")}
            value={draft.description}
            placeholder="Mostra os quartos livres e o preço em um período. Use quando a pessoa perguntar por vagas ou valores."
            onChange={(event) => change({ description: event.target.value })}
          />
        </Field>
        <Field
          id={`${prefix}-path`}
          label="Caminho"
          hint="Vem depois do endereço base. O que muda a cada consulta vai entre chaves: /reservas/{codigo}."
          error={errors.path}
        >
          <Input
            {...control("path")}
            spellCheck={false}
            value={draft.path}
            placeholder="/disponibilidade"
            onChange={(event) => change({ path: event.target.value })}
          />
        </Field>

        <div className="space-y-3">
          <div>
            <p className="text-sm font-medium">Parâmetros</p>
            <p className="text-sm text-muted-foreground">
              O que o modelo preenche em cada consulta, com o que a pessoa disse.
            </p>
          </div>
          {errors.parameters && <p className="text-sm text-destructive">{errors.parameters}</p>}
          {draft.parameters.map((parameter, index) => (
            <ParameterFields
              key={parameter.key}
              number={index + 1}
              parameter={parameter}
              inPath={places.includes(parameter.name.trim())}
              errorOf={(field) => errors[`parameters.${index}.${field}`]}
              onChange={(changes) =>
                changeParameters(
                  draft.parameters.map((item) =>
                    item.key === parameter.key ? { ...item, ...changes } : item,
                  ),
                )
              }
              onRemove={() =>
                changeParameters(draft.parameters.filter(({ key }) => key !== parameter.key))
              }
            />
          ))}
          <div className="flex flex-wrap gap-2">
            {/* The path already says the name: only what it means is missing */}
            {missing.map((place) => (
              <Button
                key={place}
                type="button"
                variant="outline"
                size="sm"
                onClick={() => changeParameters([...draft.parameters, newParameter(place)])}
              >
                Explicar {`{${place}}`}
              </Button>
            ))}
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={draft.parameters.length >= MAX_PARAMETERS}
              onClick={() => changeParameters([...draft.parameters, newParameter()])}
            >
              Adicionar parâmetro
            </Button>
          </div>
        </div>

        {problem?.message && <Notice>{problem.message}</Notice>}
        {Object.keys(errors).length > 0 && <Notice>Confira os campos destacados.</Notice>}
        <div className="flex gap-2">
          <Button type="submit">{saving ? "Salvando…" : "Salvar ferramenta"}</Button>
          <Button type="button" variant="ghost" onClick={onCancel}>
            Cancelar
          </Button>
        </div>
      </fieldset>
    </form>
  );
}
