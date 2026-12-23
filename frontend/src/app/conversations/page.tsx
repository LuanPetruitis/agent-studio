import type { Metadata } from "next";

import { AllConversations } from "@/components/conversations/all-conversations";

export const metadata: Metadata = { title: "Conversas" };

export default function ConversationsPage() {
  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <h1 className="text-2xl font-semibold tracking-tight">Conversas</h1>
      <AllConversations />
    </div>
  );
}
