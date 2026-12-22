import {
  useMutation,
  useQuery,
  useQueryClient,
  type QueryClient,
} from "@tanstack/react-query";

import { invalidateStoppedThreadCaches } from "@/core/threads/hooks";
import { WORK_BOARD_QUERY_KEY } from "@/core/work-board/hooks";

import {
  acceptResult,
  cancelExperiment,
  declineResult,
  deleteLesson,
  fetchExperiment,
  fetchExperiments,
  fetchLessons,
  fetchRollout,
  startExperiment,
} from "./api";
import { experimentsRefetchInterval } from "./experiment";
import { fetchLastUserRequest } from "./last-request";
import type {
  ExperimentCreatePayload,
  ExperimentRecord,
  ExperimentSummary,
} from "./types";

export const HARNESS_SEARCH_QUERY_KEY = ["harness-search"] as const;
const EXPERIMENTS_KEY = [...HARNESS_SEARCH_QUERY_KEY, "experiments"] as const;
const LESSONS_KEY = [...HARNESS_SEARCH_QUERY_KEY, "lessons"] as const;

const detailKey = (experimentId: string) =>
  [...EXPERIMENTS_KEY, "detail", experimentId] as const;

/** Every experiment of the user; polls while one is queued or running. */
export function useExperiments() {
  return useQuery({
    queryKey: [...EXPERIMENTS_KEY, "list"],
    queryFn: fetchExperiments,
    refetchInterval: ({ state }) => experimentsRefetchInterval(state.data),
    refetchIntervalInBackground: false,
  });
}

/** One full record; polls while it is queued or running. */
export function useExperiment(experimentId: string) {
  return useQuery({
    queryKey: detailKey(experimentId),
    queryFn: () => fetchExperiment(experimentId),
    retry: false,
    refetchInterval: ({ state }) =>
      experimentsRefetchInterval(state.data ? [state.data] : undefined),
    refetchIntervalInBackground: false,
  });
}

/** A finished run's files with their diffs. It does not change any more. */
export function useRollout(experimentId: string, label: string) {
  return useQuery({
    queryKey: [...HARNESS_SEARCH_QUERY_KEY, "rollout", experimentId, label],
    queryFn: () => fetchRollout(experimentId, label),
    retry: false,
    staleTime: Infinity,
  });
}

/** The last message of a conversation that is not open, to prefill the request. */
export function useLastUserRequest(threadId: string | null) {
  return useQuery({
    queryKey: [...HARNESS_SEARCH_QUERY_KEY, "last-request", threadId],
    queryFn: () => fetchLastUserRequest(threadId ?? ""),
    enabled: Boolean(threadId),
    retry: false,
    staleTime: 0,
  });
}

function invalidateExperiments(queryClient: QueryClient) {
  // The inbox lists the results that wait for a decision.
  void queryClient.invalidateQueries({ queryKey: WORK_BOARD_QUERY_KEY });
  return queryClient.invalidateQueries({ queryKey: EXPERIMENTS_KEY });
}

/** Shows a decision at once; the refetch brings the stored record. */
function applyDecision(queryClient: QueryClient, summary: ExperimentSummary) {
  queryClient.setQueryData<ExperimentRecord>(
    detailKey(summary.experiment_id),
    (record) => record && { ...record, decision: summary.decision },
  );
}

export function useStartExperiment() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: ExperimentCreatePayload) => startExperiment(payload),
    onSuccess: () => invalidateExperiments(queryClient),
  });
}

export function useAcceptResult() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      experimentId,
      label,
    }: {
      experimentId: string;
      label: string;
    }) => acceptResult(experimentId, label),
    onSuccess: (summary) => {
      applyDecision(queryClient, summary);
      refreshDeliveredThread(queryClient, summary.source_thread_id);
    },
    onSettled: () => invalidateExperiments(queryClient),
  });
}

/** The delivery added a turn and wrote files outside any stream of the chat. */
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

export function useDeclineResult() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (experimentId: string) => declineResult(experimentId),
    onSuccess: (summary) => applyDecision(queryClient, summary),
    onSettled: () => invalidateExperiments(queryClient),
  });
}

export function useCancelExperiment() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (experimentId: string) => cancelExperiment(experimentId),
    onSettled: () => invalidateExperiments(queryClient),
  });
}

export function useLessons(
  projectId: string | null,
  { enabled = true }: { enabled?: boolean } = {},
) {
  return useQuery({
    queryKey: [...LESSONS_KEY, { projectId }],
    queryFn: () => fetchLessons(projectId),
    enabled,
  });
}

export function useDeleteLesson() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (lessonId: string) => deleteLesson(lessonId),
    onSettled: () => queryClient.invalidateQueries({ queryKey: LESSONS_KEY }),
  });
}
