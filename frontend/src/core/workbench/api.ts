import { useQuery } from "@tanstack/react-query";

import { fetch } from "@/core/api/fetcher";
import { getBackendBaseURL } from "@/core/config";
import type { WorkspaceChangeSummary } from "@/core/workspace-changes/types";

export interface ThreadFile {
  path: string;
  size: number;
  modified: number;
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
