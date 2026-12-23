import type { Metadata } from "next";
import { Suspense } from "react";

import { AgentEditor } from "@/components/agents/edit-agent";

export const metadata: Metadata = { title: "Editar agente" };

export default function EditAgentPage({ params }: PageProps<"/agents/[id]">) {
  return (
    // The id is only known when someone opens the page, so the build stops at this boundary
    <Suspense fallback={<p className="text-muted-foreground">Carregando agente…</p>}>
      {/* Not useParams: it follows the address, and this page stays alive, hidden, after the
          person leaves it. The params of the page never change. */}
      {params.then(({ id }) => (
        <AgentEditor key={id} id={id} />
      ))}
    </Suspense>
  );
}
