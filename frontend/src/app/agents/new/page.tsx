import type { Metadata } from "next";

import { NewAgent } from "@/components/agents/new-agent";

export const metadata: Metadata = { title: "Novo agente" };

export default function NewAgentPage() {
  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <h1 className="text-2xl font-semibold tracking-tight">Novo agente</h1>
      <NewAgent />
    </div>
  );
}
