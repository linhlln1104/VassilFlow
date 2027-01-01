import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { fetch } from "@/core/api/fetcher";
import { getBackendBaseURL } from "@/core/config";
import type { WorkspaceChangeSummary } from "@/core/workspace-changes/types";

export interface ThreadFile {
  path: string;
  size: number;
  modified: number;
}

export interface DeletedFile {
  id: string;
  path: string;
  size: number;
  deleted_at: number;
}

export interface RunChanges {
  run_id: string;
  status: string;
  created_at: string;
  summary: WorkspaceChangeSummary;
}

async function getJSON<T>(path: string, signal: AbortSignal): Promise<T> {
  const response = await fetch(`${getBackendBaseURL()}${path}`, { signal });
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return (await response.json()) as T;
}

export function threadFilesQueryKey(threadId: string) {
  return ["thread-files", threadId] as const;
}

export function useThreadFiles(threadId: string, enabled: boolean) {
  return useQuery({
    queryKey: threadFilesQueryKey(threadId),
    queryFn: ({ signal }) =>
      getJSON<{ files: ThreadFile[]; truncated: boolean }>(
        `/api/threads/${encodeURIComponent(threadId)}/files`,
        signal,
      ),
    enabled,
    retry: false,
    refetchOnWindowFocus: false,
  });
}

export function deletedFilesQueryKey(threadId: string) {
  return ["thread-deleted-files", threadId] as const;
}

export function useDeletedFiles(threadId: string, enabled: boolean) {
  return useQuery({
    queryKey: deletedFilesQueryKey(threadId),
    queryFn: ({ signal }) =>
      getJSON<{ files: DeletedFile[] }>(
        `/api/threads/${encodeURIComponent(threadId)}/deleted-files`,
        signal,
      ),
    enabled,
    retry: false,
    refetchOnWindowFocus: false,
  });
}

/** Resolves to why the file did not come back, or to null when it did. */
export type RestoreOutcome = "busy" | "taken" | "failed" | null;

export function useRestoreFile(threadId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (id: string): Promise<RestoreOutcome> => {
      const response = await fetch(
        `${getBackendBaseURL()}/api/threads/${encodeURIComponent(threadId)}/deleted-files/${encodeURIComponent(id)}/restore`,
        { method: "POST" },
      );
      if (response.ok) return null;
      if (response.status !== 409) return "failed";
      const body = (await response.json().catch(() => null)) as {
        detail?: { code?: unknown };
      } | null;
      return body?.detail?.code === "name_taken" ? "taken" : "busy";
    },
    onSettled: () =>
      Promise.all([
        queryClient.invalidateQueries({
          queryKey: deletedFilesQueryKey(threadId),
        }),
        queryClient.invalidateQueries({
          queryKey: threadFilesQueryKey(threadId),
        }),
      ]),
  });
}

export function threadChangesQueryKey(threadId: string) {
  return ["thread-workspace-changes", threadId] as const;
}

export function useThreadChanges(threadId: string, enabled: boolean) {
  return useQuery({
    queryKey: threadChangesQueryKey(threadId),
    queryFn: ({ signal }) =>
      getJSON<{ runs: RunChanges[]; has_more: boolean }>(
        `/api/threads/${encodeURIComponent(threadId)}/workspace-changes`,
        signal,
      ),
    enabled,
    retry: false,
    refetchOnWindowFocus: false,
  });
}
