"use client";

import { useRouter } from "next/navigation";
import { startTransition, useState } from "react";

import { AgentForm } from "@/components/agents/agent-form";
import { type AgentDraft, createAgent, toDraft } from "@/lib/agents";

const EMPTY: AgentDraft = {
  name: "",
  goal: "",
  tone: "",
  language: "pt-BR",
  welcome_message: "",
  system_prompt: "",
  model: "claude-opus-5-6",
  effort: "medium",
  max_tokens: 16_000,
};

export function NewAgent() {
  const router = useRouter();
  const [formNumber, setFormNumber] = useState(0);

  async function create(draft: AgentDraft): Promise<AgentDraft> {
    const agent = await createAgent(draft);
    startTransition(() => {
      router.push(`/agents/${agent.id}`);
      // Next.js hides this page instead of destroying it: without a new form, the next
      // "Novo agente" would open filled with this one
      setFormNumber((current) => current + 1);
    });
    return toDraft(agent);
  }

  return (
    <AgentForm key={formNumber} initial={EMPTY} submitLabel="Criar agente" isNew onSave={create} />
  );
}
