import Link from "next/link";

import { AgentList } from "@/components/agents/agent-list";
import { buttonVariants } from "@/components/ui/button";

export default function Home() {
  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <header className="flex items-center justify-between gap-4">
        <h1 className="text-2xl font-semibold tracking-tight">Agentes</h1>
        <Link href="/agents/new" className={buttonVariants({ size: "lg" })}>
          Novo agente
        </Link>
      </header>
      <AgentList />
    </div>
  );
}
