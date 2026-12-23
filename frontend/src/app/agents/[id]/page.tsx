import type { Metadata } from "next";
import { Suspense } from "react";

import { EditAgent } from "@/components/agents/edit-agent";

export const metadata: Metadata = { title: "Editar agente" };

export default function EditAgentPage() {
  return (
    // The id is only known when someone opens the page, so the build stops at this boundary
    <Suspense fallback={<p className="text-muted-foreground">Carregando agente…</p>}>
      <EditAgent />
    </Suspense>
  );
}
