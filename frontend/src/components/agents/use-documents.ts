import { useCallback, useEffect, useState } from "react";

import { type AgentDocument, listDocuments } from "@/lib/documents";

const POLL_MS = 2_000;
const RETRY_MS = 5_000;

/**
 * The documents of an agent, always as the server tells. While one of them waits to be read, the
 * list is asked again every two seconds. Then it stops.
 */
export function useDocuments(agentId: string) {
  const [documents, setDocuments] = useState<AgentDocument[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    // Cancelling also discards an old answer that arrives after a deletion
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout> | undefined;

    async function load() {
      try {
        const list = await listDocuments(agentId, controller.signal);
        if (controller.signal.aborted) return;
        setDocuments(list);
        setFailed(false);
        if (list.some(({ status }) => status === "queued" || status === "processing")) {
          timer = setTimeout(load, POLL_MS);
        }
      } catch {
        if (controller.signal.aborted) return;
        setFailed(true);
        timer = setTimeout(load, RETRY_MS);
      }
    }
    void load();

    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [agentId, attempt]);

  const refresh = useCallback(() => setAttempt((current) => current + 1), []);
  return { documents, failed, refresh };
}
