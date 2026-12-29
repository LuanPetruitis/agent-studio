import { useCallback, useEffect, useState } from "react";

import { type Integration, loadTools, type Tool } from "@/lib/tools";

/** The APIs and the tools of an agent. What was loaded stays while it is asked again. */
export function useTools(agentId: string) {
  const [data, setData] = useState<{ integrations: Integration[]; tools: Tool[] } | null>(null);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    // Cancelling also discards an old answer that arrives after a change
    const controller = new AbortController();
    loadTools(agentId, controller.signal)
      .then((loaded) => {
        if (controller.signal.aborted) return;
        setData(loaded);
        setFailed(false);
      })
      .catch(() => {
        if (!controller.signal.aborted) setFailed(true);
      });
    return () => controller.abort();
  }, [agentId, attempt]);

  const refresh = useCallback(() => setAttempt((current) => current + 1), []);
  return { data, failed, refresh };
}
