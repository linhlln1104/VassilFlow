import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { refreshDeliveredThread } from "@/core/threads/delivery";

import {
  acceptWorkItem,
  createAgentTeam,
  createWorkItem,
  declineWorkItem,
  deleteAgentTeam,
  deleteWorkItem,
  fetchAgentRoster,
  fetchAgentTeams,
  fetchWorkInbox,
  fetchWorkItem,
  fetchWorkItems,
  redoWorkItem,
  startWorkItem,
  stopWorkItem,
  takeWorkPart,
  updateAgentTeam,
  updateWorkItem,
} from "./api";
import {
  mergeSubtaskEntries,
  WORK_BOARD_IDLE_POLL_MS,
  WORK_INBOX_POLL_MS,
  workItemsRefetchInterval,
} from "./board";
import type {
  AgentTeamPayload,
  InboxEntry,
  WorkItem,
  WorkItemCreatePayload,
  WorkItemUpdatePayload,
} from "./types";

export const WORK_BOARD_QUERY_KEY = ["work-board"] as const;
const ITEMS_KEY = [...WORK_BOARD_QUERY_KEY, "items"] as const;
const TEAMS_KEY = [...WORK_BOARD_QUERY_KEY, "teams"] as const;
const ROSTER_KEY = [...WORK_BOARD_QUERY_KEY, "agents"] as const;
const INBOX_KEY = [...WORK_BOARD_QUERY_KEY, "inbox"] as const;

/** The board's items; polls fast while any item has a phase, calmly otherwise. */
export function useWorkItems(
  projectId: string | null,
  { enabled = true }: { enabled?: boolean } = {},
) {
  return useQuery({
    queryKey: [...ITEMS_KEY, "list", { projectId }],
    queryFn: () => fetchWorkItems(projectId),
    enabled,
    // A chat elsewhere can propose work at any time.
    refetchInterval: ({ state }) =>
      workItemsRefetchInterval(state.data?.items) || WORK_BOARD_IDLE_POLL_MS,
    refetchIntervalInBackground: false,
  });
}

/** One item with its subtasks; polls while it or a subtask is active. */
export function useWorkItem(
  itemId: string | null,
  { enabled = true }: { enabled?: boolean } = {},
) {
  return useQuery({
    queryKey: [...ITEMS_KEY, "detail", itemId],
    queryFn: () => fetchWorkItem(itemId ?? ""),
    enabled: enabled && Boolean(itemId),
    retry: false,
    refetchInterval: ({ state }) => {
      const item = state.data;
      if (!item) return false;
      return workItemsRefetchInterval([item, ...item.subtasks]);
    },
    refetchIntervalInBackground: false,
  });
}

function useInvalidateBoard() {
  const queryClient = useQueryClient();
  return () =>
    queryClient.invalidateQueries({ queryKey: WORK_BOARD_QUERY_KEY });
}

export function useCreateWorkItem() {
  const invalidate = useInvalidateBoard();
  return useMutation({
    mutationFn: (payload: WorkItemCreatePayload) => createWorkItem(payload),
    onSuccess: () => invalidate(),
  });
}

export function useUpdateWorkItem() {
  const invalidate = useInvalidateBoard();
  return useMutation({
    mutationFn: ({
      itemId,
      payload,
    }: {
      itemId: string;
      payload: WorkItemUpdatePayload;
    }) => updateWorkItem(itemId, payload),
    onSettled: () => invalidate(),
  });
}

export function useDeleteWorkItem() {
  const invalidate = useInvalidateBoard();
  return useMutation({
    mutationFn: (itemId: string) => deleteWorkItem(itemId),
    onSuccess: () => invalidate(),
  });
}

export function useStartWorkItem() {
  const invalidate = useInvalidateBoard();
  return useMutation({
    mutationFn: ({
      itemId,
      acceptance,
    }: {
      itemId: string;
      acceptance?: boolean;
    }) => startWorkItem(itemId, { acceptance }),
    onSettled: () => invalidate(),
  });
}

/** The item exists, but nothing runs for it. */
export class WorkNotStartedError extends Error {
  readonly item: WorkItem;

  constructor(item: WorkItem, cause: unknown) {
    super(cause instanceof Error ? cause.message : "", { cause });
    this.name = "WorkNotStartedError";
    this.item = item;
  }
}

/** Creates an item and runs it at once: the user's own words are the approval. */
export function useAssignWork() {
  const invalidate = useInvalidateBoard();
  return useMutation({
    mutationFn: async (payload: WorkItemCreatePayload) => {
      const item = await createWorkItem(payload);
      try {
        return await startWorkItem(item.id);
      } catch (error) {
        throw new WorkNotStartedError(item, error);
      }
    },
    onSettled: () => invalidate(),
  });
}

export function useStopWorkItem() {
  const invalidate = useInvalidateBoard();
  return useMutation({
    mutationFn: (itemId: string) => stopWorkItem(itemId),
    onSettled: () => invalidate(),
  });
}

/** Fails with `WorkFilesChangedError` when the user has to decide about files. */
export function useAcceptWorkItem() {
  const queryClient = useQueryClient();
  const invalidate = useInvalidateBoard();
  return useMutation({
    mutationFn: ({
      itemId,
      keepBoth,
    }: {
      itemId: string;
      keepBoth?: boolean;
    }) => acceptWorkItem(itemId, { keepBoth }),
    onSuccess: (item) => {
      if (item.source_thread_id) {
        refreshDeliveredThread(queryClient, item.source_thread_id);
      }
    },
    onSettled: () => invalidate(),
  });
}

export function useRedoWorkItem() {
  const invalidate = useInvalidateBoard();
  return useMutation({
    mutationFn: ({ itemId, notes }: { itemId: string; notes: string }) =>
      redoWorkItem(itemId, notes),
    onSettled: () => invalidate(),
  });
}

export function useTakeWorkPart() {
  const invalidate = useInvalidateBoard();
  return useMutation({
    mutationFn: (partId: string) => takeWorkPart(partId),
    onSettled: () => invalidate(),
  });
}

export function useDeclineWorkItem() {
  const invalidate = useInvalidateBoard();
  return useMutation({
    mutationFn: (itemId: string) => declineWorkItem(itemId),
    onSettled: () => invalidate(),
  });
}

export function useAgentTeams({ enabled = true }: { enabled?: boolean } = {}) {
  return useQuery({
    queryKey: TEAMS_KEY,
    queryFn: fetchAgentTeams,
    enabled,
  });
}

export function useSaveAgentTeam() {
  const invalidate = useInvalidateBoard();
  return useMutation({
    mutationFn: ({
      teamId,
      payload,
    }: {
      teamId: string | null;
      payload: AgentTeamPayload;
    }) =>
      teamId ? updateAgentTeam(teamId, payload) : createAgentTeam(payload),
    onSuccess: () => invalidate(),
  });
}

export function useDeleteAgentTeam() {
  const invalidate = useInvalidateBoard();
  return useMutation({
    mutationFn: (teamId: string) => deleteAgentTeam(teamId),
    onSuccess: () => invalidate(),
  });
}

/**
 * The roster; refreshes every few seconds while an agent is working, unless
 * the caller only needs the agents' names.
 */
export function useAgentRoster({
  enabled = true,
  live = true,
}: { enabled?: boolean; live?: boolean } = {}) {
  return useQuery({
    queryKey: ROSTER_KEY,
    queryFn: fetchAgentRoster,
    enabled,
    refetchInterval: ({ state }) =>
      live &&
      (state.data?.agents ?? []).some((agent) => agent.state === "working")
        ? 5000
        : false,
    refetchIntervalInBackground: false,
  });
}

// At module level, so that the merged entries keep their identity.
const selectInbox = ({ entries }: { entries: InboxEntry[] }) => ({
  entries: mergeSubtaskEntries(entries),
});

/** The inbox. The sidebar passes `poll`; the inbox page reads the same cache. */
export function useWorkInbox({
  enabled = true,
  poll = false,
}: { enabled?: boolean; poll?: boolean } = {}) {
  return useQuery({
    queryKey: INBOX_KEY,
    queryFn: fetchWorkInbox,
    select: selectInbox,
    enabled,
    // A server without the board answers 404; the next poll asks again.
    retry: false,
    refetchInterval: poll ? WORK_INBOX_POLL_MS : false,
    refetchIntervalInBackground: false,
  });
}
