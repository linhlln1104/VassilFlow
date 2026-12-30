import { fetch } from "@/core/api/fetcher";
import { getBackendBaseURL } from "@/core/config";

export interface FeaturesResponse {
  voice_input?: {
    enabled: boolean;
    max_audio_bytes: number;
    max_duration_seconds: number;
  };
  run_inputs?: boolean;
  sidebar_run_status?: boolean;
  tool_approval?: {
    enabled: boolean;
    default_mode: "ask" | "auto" | "full";
    allowed_modes: ("ask" | "auto" | "full")[];
  };
  agents_api: { enabled: boolean };
  browser_control?: { enabled: boolean };
  mcp_tasks?: { enabled: boolean };
  subagent_batches?: {
    enabled?: boolean;
    repository_available?: boolean;
    worker_running?: boolean;
    max_running?: number;
  };
  conversation_references?: {
    enabled?: boolean;
    max_references?: number;
  };
  knowledge_base?: {
    scope_selection_enabled?: boolean;
  };
  scheduled_tasks?: {
    available?: boolean;
    running?: boolean;
    tool_enabled?: boolean;
    group_notifications?: boolean;
    min_interval_seconds?: number;
  };
  thread_activity?: {
    available?: boolean;
  };
  /** The work board, agent teams, roster and inbox (`/api/work/*`). */
  work_board?: boolean;
  /** Read-only view of the harness sections of config.yaml. */
  harness?: {
    progress_guard?: boolean;
    step_budget?: boolean;
    compaction_rearm_fraction?: number | null;
    handoff_sections?: boolean;
    write_check?: boolean;
    run_verdict?: boolean;
    judge?: boolean;
    data_policy?: string;
    harness_search?: boolean;
    harness_search_max_k?: number;
    harness_search_profile?: string;
    model_routing?: boolean;
    auto_delegate?: boolean;
    parallel_subtasks?: number;
  };
}

export interface HarnessSettings {
  progressGuard: boolean;
  stepBudget: boolean;
  /** Share of growth before compaction runs again; null when re-arm is off. */
  compactionRearmFraction: number | null;
  handoffSections: boolean;
  writeCheck: boolean;
  runVerdict: boolean;
  judge: boolean;
  dataPolicy: "any" | "local_only";
  harnessSearch: boolean;
  /** Largest experiment size the server accepts. */
  harnessSearchMaxK: number;
  harnessSearchProfile: "reference" | "optimized";
  modelRouting: boolean;
  autoDelegate: boolean;
  /** Subtasks of one work item that may run at the same time. */
  parallelSubtasks: number;
}

export interface ScheduledTasksFeature {
  /** The scheduled-task APIs exist on this server. */
  available: boolean;
  /** This Gateway's scheduler is running: tasks run on schedule and new tasks can be created. */
  running: boolean;
  /** Chats can create and manage tasks, and runs can pause their own schedule. */
  toolEnabled: boolean;
  /** Explicit support is required before submitting an additional Feishu group. */
  groupNotifications: boolean;
  /** Shortest interval and earliest one-time delay, in seconds. */
  minIntervalSeconds: number;
}

/**
 * Assumed when the backend sends no `scheduled_tasks` block (an older backend
 * or a test mock): the page keeps working as before, and chat-only copy (stop
 * conditions, "ask in any chat") stays hidden.
 */
export const DEFAULT_SCHEDULED_TASKS_FEATURE: ScheduledTasksFeature = {
  available: true,
  running: true,
  toolEnabled: false,
  groupNotifications: false,
  minIntervalSeconds: 60,
};

export interface ThreadActivityFeature {
  /**
   * The activity feed, read markers and unread state exist (SQL persistence).
   * When false the sidebar does not poll and chats are never marked read.
   */
  available: boolean;
  /** Optional sidebar run markers, independent of the activity feed. */
  sidebarRunStatus: boolean;
}

/** Assumed while loading, on error, and when an older backend sends no block. */
export const DEFAULT_THREAD_ACTIVITY_FEATURE: ThreadActivityFeature = {
  available: false,
  sidebarRunStatus: false,
};

export interface ConversationReferencesCapability {
  enabled: boolean;
  maxReferences: number;
}

export interface SubagentBatchesCapability {
  repositoryAvailable: boolean;
  workerRunning: boolean;
  maxRunning: number;
}

export async function fetchFeatures(
  signal?: AbortSignal,
): Promise<FeaturesResponse> {
  const res = await fetch(`${getBackendBaseURL()}/api/features`, { signal });
  if (!res.ok) {
    throw new Error(`Failed to load features: ${res.statusText}`);
  }
  return (await res.json()) as FeaturesResponse;
}

export async function fetchAgentsApiEnabled(): Promise<boolean> {
  return (await fetchFeatures()).agents_api.enabled;
}

export async function fetchBrowserControlEnabled(): Promise<boolean> {
  return (await fetchFeatures()).browser_control?.enabled ?? false;
}

export async function fetchMcpTasksEnabled(): Promise<boolean> {
  return (await fetchFeatures()).mcp_tasks?.enabled ?? false;
}

export async function fetchSubagentBatchesCapability(): Promise<SubagentBatchesCapability> {
  const feature = (await fetchFeatures()).subagent_batches;
  const legacyEnabled = feature?.enabled ?? false;
  return {
    repositoryAvailable: feature?.repository_available ?? legacyEnabled,
    workerRunning: feature?.worker_running ?? legacyEnabled,
    maxRunning: feature?.max_running ?? 0,
  };
}

export async function fetchConversationReferencesCapability(): Promise<ConversationReferencesCapability> {
  const features = await fetchFeatures();
  const capability = features.conversation_references;
  const maxReferences = capability?.max_references;
  return {
    enabled: capability?.enabled === true,
    maxReferences:
      typeof maxReferences === "number" &&
      Number.isInteger(maxReferences) &&
      maxReferences > 0
        ? maxReferences
        : 0,
  };
}

export async function fetchKnowledgeBaseFeature(): Promise<{
  scopeSelectionEnabled: boolean;
}> {
  const feature = (await fetchFeatures()).knowledge_base;
  return {
    scopeSelectionEnabled: feature?.scope_selection_enabled ?? false,
  };
}

export async function fetchScheduledTasksFeature(): Promise<ScheduledTasksFeature> {
  const feature = (await fetchFeatures()).scheduled_tasks;
  const defaults = DEFAULT_SCHEDULED_TASKS_FEATURE;
  const minInterval = feature?.min_interval_seconds;
  return {
    available:
      typeof feature?.available === "boolean"
        ? feature.available
        : defaults.available,
    running:
      typeof feature?.running === "boolean"
        ? feature.running
        : defaults.running,
    toolEnabled:
      typeof feature?.tool_enabled === "boolean"
        ? feature.tool_enabled
        : defaults.toolEnabled,
    groupNotifications: feature?.group_notifications === true,
    minIntervalSeconds:
      typeof minInterval === "number" &&
      Number.isInteger(minInterval) &&
      minInterval > 0
        ? minInterval
        : defaults.minIntervalSeconds,
  };
}

export async function fetchThreadActivityFeature(): Promise<ThreadActivityFeature> {
  const features = await fetchFeatures();
  return {
    available: features.thread_activity?.available === true,
    sidebarRunStatus: features.sidebar_run_status === true,
  };
}

/**
 * The work board (`work_board.enabled` with a database). Off when an older
 * backend sends no flag, so nothing calls `/api/work/*` there.
 */
export function normalizeWorkBoardEnabled(features: FeaturesResponse): boolean {
  return features.work_board === true;
}

export async function fetchWorkBoardEnabled(): Promise<boolean> {
  return normalizeWorkBoardEnabled(await fetchFeatures());
}

/**
 * The harness block, or null when the server does not send one (an older
 * Gateway). Anything that is not exactly `true` reads as off.
 */
export function normalizeHarnessSettings(
  features: FeaturesResponse,
): HarnessSettings | null {
  const harness = features.harness;
  if (!harness || typeof harness !== "object") {
    return null;
  }
  const fraction = harness.compaction_rearm_fraction;
  const parallel = harness.parallel_subtasks;
  const maxK = harness.harness_search_max_k;
  return {
    progressGuard: harness.progress_guard === true,
    stepBudget: harness.step_budget === true,
    compactionRearmFraction:
      typeof fraction === "number" && Number.isFinite(fraction) && fraction > 0
        ? fraction
        : null,
    handoffSections: harness.handoff_sections === true,
    writeCheck: harness.write_check === true,
    runVerdict: harness.run_verdict === true,
    judge: harness.judge === true,
    dataPolicy: harness.data_policy === "local_only" ? "local_only" : "any",
    harnessSearch: harness.harness_search === true,
    harnessSearchProfile:
      harness.harness_search_profile === "optimized"
        ? "optimized"
        : "reference",
    harnessSearchMaxK:
      typeof maxK === "number" && Number.isInteger(maxK) && maxK > 1 ? maxK : 1,
    modelRouting: harness.model_routing === true,
    autoDelegate: harness.auto_delegate === true,
    parallelSubtasks:
      typeof parallel === "number" && parallel > 1 ? parallel : 1,
  };
}

export async function fetchHarnessSettings(): Promise<HarnessSettings | null> {
  return normalizeHarnessSettings(await fetchFeatures());
}
