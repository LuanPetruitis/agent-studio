import { type SubmitEvent, useId, useRef, useState } from "react";

import { Field, focusFirstError } from "@/components/form-field";
import { Notice } from "@/components/notice";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import {
  type AuthKind,
  describeSaveIntegrationError,
  type FormProblem,
  type Integration,
  type IntegrationDraft,
  needsName,
  saveIntegration,
} from "@/lib/tools";
import { useUnsavedWarning } from "@/lib/use-unsaved-warning";

const AUTH_KINDS: Record<AuthKind, string> = {
  bearer: "Token no cabeçalho Authorization (Bearer)",
  header: "Token em outro cabeçalho",
  query: "Token no endereço (query)",
  none: "Sem autenticação",
};

type Props = {
  agentId: string;
  /** Without it, the form creates a new one. */
  integration?: Integration;
  onSaved: () => void;
  onCancel: () => void;
};

export function IntegrationForm({ agentId, integration, onSaved, onCancel }: Props) {
  const [initial] = useState<IntegrationDraft>(() => ({
    name: integration?.name ?? "",
    base_url: integration?.base_url ?? "",
    auth_kind: integration?.auth_kind ?? "bearer",
    auth_name: integration?.auth_name ?? "",
    token: "",
  }));
  const [draft, setDraft] = useState(initial);
  const [saving, setSaving] = useState(false);
  const [problem, setProblem] = useState<FormProblem | null>(null);
  const formRef = useRef<HTMLFormElement>(null);
  const prefix = useId();
  const errors = problem?.fields ?? {};
  const keepsToken = integration !== undefined && integration.auth_kind !== "none";

  useUnsavedWarning(JSON.stringify(draft) !== JSON.stringify(initial) && !saving, onCancel);

  const change = (changes: Partial<IntegrationDraft>) =>
    setDraft((current) => ({ ...current, ...changes }));

  async function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (saving) return;
    setSaving(true);
    setProblem(null);
    try {
      await saveIntegration(agentId, draft, integration?.id);
      onSaved();
    } catch (error) {
      setProblem(describeSaveIntegrationError(error));
      focusFirstError(formRef.current);
    } finally {
      setSaving(false);
    }
  }

  const control = (field: keyof IntegrationDraft) => ({
    id: `${prefix}-${field}`,
    "aria-invalid": field in errors,
    "aria-describedby": `${prefix}-${field}-help`,
  });

  return (
    // noValidate: the backend owns the rules, and its errors appear next to each field
    <form
      ref={formRef}
      onSubmit={submit}
      noValidate
      autoComplete="off"
      aria-label={integration ? `Editar ${integration.name}` : "Nova API"}
    >
      <fieldset disabled={saving} className="min-w-0 space-y-4">
        <Field
          id={`${prefix}-name`}
          label="Nome da API"
          hint="Só para você reconhecer. O modelo não vê."
          error={errors.name}
        >
          <Input
            {...control("name")}
            value={draft.name}
            placeholder="Sistema de reservas"
            onChange={(event) => change({ name: event.target.value })}
          />
        </Field>
        <Field
          id={`${prefix}-base_url`}
          label="Endereço base"
          hint="A parte que se repete em todas as consultas."
          error={errors.base_url}
        >
          <Input
            {...control("base_url")}
            inputMode="url"
            spellCheck={false}
            value={draft.base_url}
            placeholder="https://api.exemplo.com/v1"
            onChange={(event) => change({ base_url: event.target.value })}
          />
        </Field>
        <Field id={`${prefix}-auth_kind`} label="Autenticação" error={errors.auth_kind}>
          <NativeSelect
            {...control("auth_kind")}
            className="w-full"
            value={draft.auth_kind}
            onChange={(event) => change({ auth_kind: event.target.value as AuthKind })}
          >
            {Object.entries(AUTH_KINDS).map(([value, label]) => (
              <NativeSelectOption key={value} value={value}>
                {label}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </Field>
        {needsName(draft.auth_kind) && (
          <Field
            id={`${prefix}-auth_name`}
            label={draft.auth_kind === "header" ? "Nome do cabeçalho" : "Nome do campo no endereço"}
            hint="Está na documentação da API."
            error={errors.auth_name}
          >
            <Input
              {...control("auth_name")}
              spellCheck={false}
              value={draft.auth_name}
              placeholder={draft.auth_kind === "header" ? "X-API-Key" : "api_key"}
              onChange={(event) => change({ auth_name: event.target.value })}
            />
          </Field>
        )}
        {draft.auth_kind !== "none" && (
          <Field
            id={`${prefix}-token`}
            label="Token"
            hint={
              keepsToken
                ? "Deixe vazio para manter o atual. Se mudar o servidor, digite de novo."
                : "É guardado cifrado. Não volta para a tela nem vai para o modelo."
            }
            error={errors.token}
          >
            <Input
              {...control("token")}
              type="password"
              // It is not the password of this site: the browser should not offer to keep it
              autoComplete="off"
              spellCheck={false}
              value={draft.token}
              onChange={(event) => change({ token: event.target.value })}
            />
          </Field>
        )}

        {problem?.message && <Notice>{problem.message}</Notice>}
        <div className="flex gap-2">
          <Button type="submit">{saving ? "Salvando…" : "Salvar API"}</Button>
          <Button type="button" variant="ghost" onClick={onCancel}>
            Cancelar
          </Button>
        </div>
      </fieldset>
    </form>
  );
}
