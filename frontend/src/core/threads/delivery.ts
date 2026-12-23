import type { QueryClient } from "@tanstack/react-query";

import { invalidateStoppedThreadCaches } from "./hooks";

/** An accepted result added a turn and files outside any stream of the chat. */
export function refreshDeliveredThread(
  queryClient: QueryClient,
  threadId: string,
) {
  invalidateStoppedThreadCaches(queryClient, threadId);
  void queryClient.invalidateQueries({
    queryKey: ["artifact"],
    predicate: (query) => query.queryKey[2] === threadId,
  });
  void queryClient.invalidateQueries({
    queryKey: ["uploads", "list", threadId],
  });
  void queryClient.invalidateQueries({
    queryKey: ["workspace-changes", threadId],
  });
}
