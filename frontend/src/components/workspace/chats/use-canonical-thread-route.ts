import { useRouter } from "next/navigation";
import { useEffect } from "react";

import type { AgentThread } from "@/core/threads/types";
import { isLeadAgentId, pathOfThread } from "@/core/threads/utils";

/**
 * Sends the user to the page of the agent a stored thread is bound to. The
 * Gateway refuses a run of any other agent in that thread.
 */
export function useCanonicalThreadRoute(
  thread: AgentThread | null | undefined,
  assistantId: string,
  { enabled }: { enabled: boolean },
) {
  const router = useRouter();
  useEffect(() => {
    if (!enabled || !thread) return;
    const agentName = isLeadAgentId(assistantId) ? undefined : assistantId;
    // Rows older than the binding name their agent only in the metadata; a run
    // from this page upgrades them.
    if (
      (!thread.assistant_id || isLeadAgentId(thread.assistant_id)) &&
      agentName !== undefined &&
      thread.metadata?.agent_name === agentName
    ) {
      return;
    }
    const canonicalPath = pathOfThread(thread);
    if (
      canonicalPath !==
      pathOfThread(thread.thread_id, { agent_name: agentName })
    ) {
      router.replace(canonicalPath);
    }
  }, [assistantId, enabled, router, thread]);
}
