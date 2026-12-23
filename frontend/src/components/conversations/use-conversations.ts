import { useCallback, useEffect, useState } from "react";

import { type ConversationSummary, listConversations } from "@/lib/chat";

type Loaded = { agentId: string | null; conversations: ConversationSummary[] | "failed" };

/** The list of one agent, or of all with null. While it loads again, the old one stays. */
export function useConversations(agentId: string | null) {
  const [loaded, setLoaded] = useState<Loaded | null>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    listConversations(agentId, controller.signal)
      .then((conversations) => setLoaded({ agentId, conversations }))
      .catch(() => {
        if (!controller.signal.aborted) setLoaded({ agentId, conversations: "failed" });
      });
    return () => controller.abort();
  }, [agentId, attempt]);

  const refresh = useCallback(() => setAttempt((current) => current + 1), []);
  // The list of another agent must not appear under this one's name
  return { conversations: loaded?.agentId === agentId ? loaded.conversations : null, refresh };
}
