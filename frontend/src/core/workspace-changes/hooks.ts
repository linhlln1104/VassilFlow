import { useQueries, useQuery } from "@tanstack/react-query";

import { fetchWorkspaceChanges } from "./api";
import { type MergedChanges, mergeRunChanges } from "./summary";
import type { WorkspaceChangesResponse } from "./types";

export function workspaceChangesQueryKey(
  threadId: string | undefined,
  runId: string | undefined,
  includeFiles: boolean,
  includeDiff: boolean,
) {
  return [
    "workspace-changes",
    threadId,
    runId,
    includeFiles,
    includeDiff,
  ] as const;
}

export function useWorkspaceChanges({
  threadId,
  runId,
  includeFiles = true,
  includeDiff = true,
  enabled = true,
}: {
  threadId?: string;
  runId?: string;
  includeFiles?: boolean;
  includeDiff?: boolean;
  enabled?: boolean;
}) {
  return useQuery<WorkspaceChangesResponse>({
    queryKey: workspaceChangesQueryKey(
      threadId,
      runId,
      includeFiles,
      includeDiff,
    ),
    queryFn: () => {
      if (!threadId || !runId) {
        throw new Error("threadId and runId are required");
      }
      return fetchWorkspaceChanges({
        threadId,
        runId,
        includeFiles,
        includeDiff,
      });
    },
    enabled: enabled && Boolean(threadId) && Boolean(runId),
    retry: false,
    staleTime: 5 * 60 * 1000,
    refetchOnWindowFocus: false,
  });
}

/** The files that the runs of one request changed, without their lines; `null` until all are known. */
export function useRequestChanges(
  threadId: string,
  runIds: readonly string[],
  enabled: boolean,
): MergedChanges | null {
  return useQueries({
    queries: runIds.map((runId) => ({
      queryKey: workspaceChangesQueryKey(threadId, runId, true, false),
      queryFn: () =>
        fetchWorkspaceChanges({ threadId, runId, includeDiff: false }),
      enabled,
      retry: false,
      staleTime: 5 * 60 * 1000,
      refetchOnWindowFocus: false,
    })),
    combine: (results) =>
      results.some((result) => result.isPending)
        ? null
        : mergeRunChanges(
            runIds.flatMap((runId, index) => {
              const changes = results[index]?.data;
              return changes?.available ? [{ runId, changes }] : [];
            }),
          ),
  });
}
