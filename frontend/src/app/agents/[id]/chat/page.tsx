import type { Metadata } from "next";
import { Suspense } from "react";

import { NewConversationScreen } from "@/components/conversations/conversation-screen";

export const metadata: Metadata = { title: "Nova conversa" };

export default function NewConversationPage({ params }: PageProps<"/agents/[id]/chat">) {
  return (
    <Suspense fallback={<p className="text-muted-foreground">Carregando conversa…</p>}>
      {params.then(({ id }) => (
        <NewConversationScreen key={id} agentId={id} />
      ))}
    </Suspense>
  );
}
