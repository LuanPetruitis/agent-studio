import type { Metadata } from "next";
import { Suspense } from "react";

import { ConversationScreen } from "@/components/conversations/conversation-screen";

export const metadata: Metadata = { title: "Conversa" };

export default function ConversationPage({ params }: PageProps<"/conversations/[id]">) {
  return (
    <Suspense fallback={<p className="text-muted-foreground">Carregando conversa…</p>}>
      {params.then(({ id }) => (
        <ConversationScreen key={id} target={{ conversationId: id }} />
      ))}
    </Suspense>
  );
}
