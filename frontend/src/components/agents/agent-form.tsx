"use client";

import { type SubmitEvent, type ReactNode, useEffect, useId, useRef, useState } from "react";

import { MissingKeyNotice } from "@/components/missing-key-notice";
import { Notice } from "@/components/notice";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { NativeSelect, NativeSelectOptGroup, NativeSelectOption } from "@/components/ui/native-select";
import { Textarea } from "@/components/ui/textarea";
import {
  type AgentDraft,
  CONFIG_LABELS,
  describeSaveError,
  type Effort,
  EFFORTS,
  LANGUAGES,
  type ModelId,
  MODELS,
  type SaveError,
} from "@/lib/agents";
import { PROVIDERS } from "@/lib/provider-keys";
import { useUnsavedWarning } from "@/lib/use-unsaved-warning";

function isSame(a: AgentDraft, b: AgentDraft): boolean {
  return (Object.keys(a) as (keyof AgentDraft)[]).every((field) => a[field] === b[field]);
}

type Props = {
  initial: AgentDraft;
  submitLabel: string;
  /** A new agent can always be sent. An existing one, only after a change. */
  isNew?: boolean;
  /** Save and return the draft as the server stored it. Throw to show the error. */
  onSave: (draft: AgentDraft, overwriteVersion?: number) => Promise<AgentDraft>;
  /** Discard the draft and load the version saved by someone else. */
  onReload?: () => void;
  /** Tell the page whether there is something not saved. */
  onChanged?: (changed: boolean) => void;
};

export function AgentForm({ initial, submitLabel, isNew = false, onSave, onReload, onChanged }: Props) {
  const [saved, setSaved] = useState(initial);
  const [draft, setDraft] = useState(initial);
  const [saving, setSaving] = useState(false);
  const [justSaved, setJustSaved] = useState(false);
  const [error, setError] = useState<SaveError | null>(null);
  // Next.js keeps the previous pages hidden in the document, so fixed ids would repeat
  const prefix = useId();
  const formRef = useRef<HTMLFormElement>(null);

  const changed = !isSame(draft, saved);
  useUnsavedWarning(changed && !saving, () => setDraft(saved));
  useEffect(() => onChanged?.(changed), [changed, onChanged]);

  function change<Field extends keyof AgentDraft>(field: Field, value: AgentDraft[Field]) {
    setDraft((current) => ({ ...current, [field]: value }));
    setJustSaved(false);
  }

  async function save(overwriteVersion?: number) {
    setSaving(true);
    setJustSaved(false);
    setError(null);
    try {
      const stored = await onSave(draft, overwriteVersion);
      setSaved(stored);
      setDraft(stored);
      setJustSaved(true);
    } catch (caught) {
      const described = describeSaveError(caught, draft);
      setError(described);
      if (described.kind === "fields") {
        // Follow the order of the screen, not the order of the answer
        const invalid = [...(formRef.current?.elements ?? [])].find(
          (element) => (element as HTMLInputElement).name in described.fields,
        );
        // Disabled elements cannot receive focus: wait until the form is enabled again
        requestAnimationFrame(() => (invalid as HTMLElement | undefined)?.focus());
      }
    } finally {
      setSaving(false);
    }
  }

  function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    void save();
  }

  const fieldErrors = error?.kind === "fields" ? error.fields : {};

  /** Props that connect a control to its label, hint and error. */
  function control(field: keyof AgentDraft) {
    return {
      id: `${prefix}-${field}`,
      name: field,
      "aria-invalid": field in fieldErrors,
      "aria-describedby": `${prefix}-${field}-help`,
    };
  }

  return (
    // noValidate: the backend owns the rules, and its errors appear next to each field
    <form ref={formRef} onSubmit={submit} noValidate autoComplete="off">
      <fieldset disabled={saving} className="min-w-0 space-y-6">
        <Section title="Identidade" description="Como o agente se apresenta.">
          <Field id={`${prefix}-name`} label="Nome" error={fieldErrors.name}>
            <Input
              {...control("name")}
              value={draft.name}
              placeholder="Bia"
              onChange={(event) => change("name", event.target.value)}
            />
          </Field>
          <Field
            id={`${prefix}-goal`}
            label={CONFIG_LABELS.goal}
            hint="Opcional. O que ele ajuda as pessoas a fazer?"
            error={fieldErrors.goal}
          >
            <Textarea
              {...control("goal")}
              value={draft.goal}
              placeholder="Ajudar clientes a acompanhar pedidos e trocas."
              onChange={(event) => change("goal", event.target.value)}
            />
          </Field>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field id={`${prefix}-tone`} label={CONFIG_LABELS.tone} hint="Opcional." error={fieldErrors.tone}>
              <Input
                {...control("tone")}
                value={draft.tone}
                placeholder="Simpático e direto"
                onChange={(event) => change("tone", event.target.value)}
              />
            </Field>
            <Field
              id={`${prefix}-language`}
              label={CONFIG_LABELS.language}
              hint="Se a pessoa escrever em outro, ele acompanha."
              error={fieldErrors.language}
            >
              <NativeSelect
                {...control("language")}
                className="w-full"
                value={draft.language}
                onChange={(event) => change("language", event.target.value)}
              >
                {/* An agent created through the API may use a language outside our list */}
                {!(draft.language in LANGUAGES) && (
                  <NativeSelectOption value={draft.language}>{draft.language}</NativeSelectOption>
                )}
                {Object.entries(LANGUAGES).map(([value, label]) => (
                  <NativeSelectOption key={value} value={value}>
                    {label}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </Field>
          </div>
          <Field
            id={`${prefix}-welcome_message`}
            label={CONFIG_LABELS.welcome_message}
            hint="Opcional. Aparece antes de a pessoa escrever."
            error={fieldErrors.welcome_message}
          >
            <Textarea
              {...control("welcome_message")}
              value={draft.welcome_message}
              placeholder="Olá! Qual é o número do seu pedido?"
              onChange={(event) => change("welcome_message", event.target.value)}
            />
          </Field>
        </Section>

        <Section title="Instruções" description="As regras que ele segue em toda conversa.">
          <Field
            id={`${prefix}-system_prompt`}
            label={CONFIG_LABELS.system_prompt}
            hint="Diga o que fazer, o que nunca fazer e quando chamar uma pessoa."
            error={fieldErrors.system_prompt}
          >
            <Textarea
              {...control("system_prompt")}
              className="min-h-48"
              value={draft.system_prompt}
              placeholder={
                "Responda dúvidas sobre pedidos.\nNunca prometa datas de entrega.\nSe a pessoa estiver irritada, ofereça falar com um atendente."
              }
              onChange={(event) => change("system_prompt", event.target.value)}
            />
          </Field>
        </Section>

        <Section title="Modelo" description="Quem escreve as respostas, e a que custo.">
          <Field id={`${prefix}-model`} label={CONFIG_LABELS.model} error={fieldErrors.model}>
            <NativeSelect
              {...control("model")}
              className="w-full"
              value={draft.model}
              onChange={(event) => change("model", event.target.value as ModelId)}
            >
              {PROVIDERS.map(({ id, company }) => (
                <NativeSelectOptGroup key={id} label={company}>
                  {Object.entries(MODELS)
                    .filter(([, model]) => model.provider === id)
                    .map(([value, { name, hint }]) => (
                      <NativeSelectOption key={value} value={value}>
                        {name}: {hint}
                      </NativeSelectOption>
                    ))}
                </NativeSelectOptGroup>
              ))}
            </NativeSelect>
          </Field>
          <MissingKeyNotice model={draft.model} />
          <div className="grid gap-4 sm:grid-cols-2">
            <Field id={`${prefix}-effort`} label={CONFIG_LABELS.effort} error={fieldErrors.effort}>
              <NativeSelect
                {...control("effort")}
                className="w-full"
                value={draft.effort}
                onChange={(event) => change("effort", event.target.value as Effort)}
              >
                {Object.entries(EFFORTS).map(([value, label]) => (
                  <NativeSelectOption key={value} value={value}>
                    {label}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </Field>
            <Field
              id={`${prefix}-max_tokens`}
              label={CONFIG_LABELS.max_tokens}
              hint="Inclui o raciocínio. Um limite baixo corta a resposta."
              error={fieldErrors.max_tokens}
            >
              <Input
                {...control("max_tokens")}
                type="number"
                inputMode="numeric"
                // NaN is what an empty number field gives, and React cannot show it
                value={Number.isNaN(draft.max_tokens) ? "" : draft.max_tokens}
                onChange={(event) => change("max_tokens", event.target.valueAsNumber)}
              />
            </Field>
          </div>
        </Section>

        {/* Always in sight: the form is long, and so are its instructions */}
        <div className="sticky bottom-0 z-10 space-y-3 border-t bg-background py-3">
          {error?.kind === "fields" && <Notice>Confira os campos destacados.</Notice>}
          {error?.kind === "other" && <Notice>{error.message}</Notice>}
          {error?.kind === "conflict" && (
            <Notice>
              <p>
                Alguém salvou a versão {error.currentVersion} enquanto você editava. Suas alterações
                continuam na tela, mas ainda não foram salvas.
              </p>
              <div className="flex flex-wrap gap-2">
                <Button variant="outline" onClick={() => save(error.currentVersion)}>
                  Salvar as minhas por cima
                </Button>
                <Button variant="ghost" onClick={onReload}>
                  Descartar as minhas e ver a atual
                </Button>
              </div>
            </Notice>
          )}
          {justSaved && <Notice tone="success">Alterações salvas.</Notice>}

          <Button type="submit" size="lg" disabled={!isNew && !changed}>
            {saving ? "Salvando…" : submitLabel}
          </Button>
        </div>
      </fieldset>
    </form>
  );
}

function Section({
  title,
  description,
  children,
}: {
  title: string;
  description: string;
  children: ReactNode;
}) {
  return (
    <Card>
      <CardHeader>
        <CardTitle role="heading" aria-level={2}>
          {title}
        </CardTitle>
        <CardDescription>{description}</CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">{children}</CardContent>
    </Card>
  );
}

function Field({
  id,
  label,
  hint,
  error,
  children,
}: {
  id: string;
  label: string;
  hint?: string;
  error?: string;
  children: ReactNode;
}) {
  return (
    <div className="space-y-1.5">
      <Label htmlFor={id}>{label}</Label>
      {children}
      <p
        id={`${id}-help`}
        className={error ? "text-sm text-destructive" : "text-sm text-muted-foreground"}
      >
        {error ?? hint}
      </p>
    </div>
  );
}
