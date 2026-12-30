import {
  useIsMutating,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";

import { refreshDeliveredThread } from "@/core/threads/delivery";

import {
  acceptWorkItem,
  createAgentTeam,
  createWorkItem,
  declineWorkItem,
  deleteAgentTeam,
  fetchAgentRoster,
  fetchAgentTeams,
  fetchWorkInbox,
  fetchWorkItem,
  fetchWorkItems,
  hideInboxChat,
  redoWorkItem,
  runWorkChecks,
  startWorkItem,
  stopWorkItem,
  takeWorkPart,
  updateAgentTeam,
  updateWorkItem,
} from "./api";
import {
  itemActions,
  mergeSubtaskEntries,
  pickedLeft,
  waitOf,
  WORK_BOARD_IDLE_POLL_MS,
  WORK_INBOX_POLL_MS,
  workItemsRefetchInterval,
} from "./board";
import { pickLeft } from "./picked-points";
import type {
  AgentTeamPayload,
  InboxEntry,
  WorkItem,
  WorkItemCreatePayload,
  WorkItemUpdatePayload,
  WorkPoint,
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

/**
 * One item with its subtasks; polls fast while it or a subtask is active, and
 * calmly while it waits for other items or another item goes on with it.
 */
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
      return (
        workItemsRefetchInterval([item, ...item.subtasks]) ||
        (waitOf(item) === "items" ||
        item.followed_by?.some(({ status }) => status !== "done")
          ? WORK_BOARD_IDLE_POLL_MS
          : false)
      );
    },
    refetchIntervalInBackground: false,
  });
}

/** Reads the board again, for changes made without a hook of their own. */
export function useInvalidateBoard() {
  const queryClient = useQueryClient();
  return () =>
    queryClient.invalidateQueries({ queryKey: WORK_BOARD_QUERY_KEY });
}

export function useCreateWorkItem() {
  const invalidate = useInvalidateBoard();
  return useMutation({
    mutationFn: (payload: WorkItemCreatePayload) => createWorkItem(payload),
    // A refusal can mean that the board shows something old.
    onSettled: () => invalidate(),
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

export function useStartWorkItem() {
  const invalidate = useInvalidateBoard();
  return useMutation({
    mutationFn: ({
      itemId,
      acceptance,
      after,
    }: {
      itemId: string;
      acceptance?: boolean;
      after?: string[];
    }) => startWorkItem(itemId, { acceptance, after }),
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

/**
 * Fails with `WorkFilesChangedError` when the user has to decide about files.
 * The points in `fixLater` stay picked on the finished item. That happens here
 * and not in the card, which can be gone before the server answers.
 */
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
      fixLater?: readonly WorkPoint[];
    }) => acceptWorkItem(itemId, { keepBoth }),
    onSuccess: (item, { fixLater }) => {
      if (fixLater) pickLeft(item.id, pickedLeft(item, fixLater));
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

/**
 * Runs a finished result. `isRunning` is read from the cache, because a run
 * takes minutes and the card can leave the page and come back meanwhile.
 */
export function useRunWorkChecks(itemId: string) {
  const invalidate = useInvalidateBoard();
  const mutationKey = [...ITEMS_KEY, "checks", itemId];
  const { mutate, reset, error } = useMutation({
    mutationKey,
    mutationFn: () => runWorkChecks(itemId),
    onSettled: () => invalidate(),
  });
  return {
    mutate,
    reset,
    error,
    isRunning: useIsMutating({ mutationKey }) > 0,
  };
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

/** Not over a run or an item: the chat waits on, only the inbox leaves it out. */
export function useHideInboxChat() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      threadId,
      runId,
    }: {
      threadId: string;
      runId: string | null;
    }) => hideInboxChat(threadId, runId),
    onSettled: () => queryClient.invalidateQueries({ queryKey: INBOX_KEY }),
  });
}

/** A proposal or a result is dropped, any other item only moves. */
export function cancelWorkItem(item: WorkItem): Promise<WorkItem> {
  return itemActions(item).decline
    ? declineWorkItem(item.id)
    : updateWorkItem(item.id, { status: "cancelled" });
}

/** The inbox. The sidebar and the inbox page read the same cache. */
export function useWorkInbox({
  enabled = true,
  pollMs = WORK_INBOX_POLL_MS,
}: { enabled?: boolean; pollMs?: number } = {}) {
  return useQuery({
    queryKey: INBOX_KEY,
    queryFn: fetchWorkInbox,
    select: selectInbox,
    enabled,
    // A server without the board answers 404; the next poll asks again.
    retry: false,
    refetchInterval: pollMs,
    refetchIntervalInBackground: false,
  });
}
