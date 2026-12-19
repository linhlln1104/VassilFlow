import type { TokenUsageInlineMode } from "../messages/usage-model";
import type { AgentThreadContext } from "../threads";

export const DEFAULT_LOCAL_SETTINGS: LocalSettings = {
  notification: {
    enabled: true,
  },
  tokenUsage: {
    headerTotal: true,
    inlineMode: "per_turn",
  },
  context: {
    model_name: undefined,
    mode: undefined,
    reasoning_effort: undefined,
  },
};

export const LOCAL_SETTINGS_KEY = "vassilflow.local-settings";
export const THREAD_MODEL_KEY_PREFIX = "vassilflow.thread-model.";
export const AGENT_CREATE_SAVE_HINT_KEY =
  "vassilflow.agent-create.save-hint-seen";

function isBrowser(): boolean {
  return typeof window !== "undefined";
}

export interface LocalSettings {
  notification: {
    enabled: boolean;
  };
  tokenUsage: {
    headerTotal: boolean;
    inlineMode: TokenUsageInlineMode;
  };
  context: Omit<
    AgentThreadContext,
    | "thread_id"
    | "is_plan_mode"
    | "thinking_enabled"
    | "subagent_enabled"
    | "model_name"
    | "reasoning_effort"
  > & {
    model_name?: string | undefined;
    mode: "flash" | "thinking" | "pro" | "ultra" | undefined;
    reasoning_effort?: "minimal" | "low" | "medium" | "high";
  };
}

/** Model choices saved on a custom agent; unset fields do not apply. */
export type AgentModelDefaults = {
  model?: string | null;
  thinking_enabled?: boolean | null;
  reasoning_effort?: "low" | "medium" | "high" | null;
};

export function hasAgentModelDefaults(
  defaults: AgentModelDefaults | null | undefined,
): defaults is AgentModelDefaults {
  return (
    !!defaults?.model ||
    defaults?.thinking_enabled != null ||
    defaults?.reasoning_effort != null
  );
}

/**
 * The composer settings an agent chat starts from. The composer always sends a
 * mode and an effort, so the agent's defaults have to be applied here for them
 * to reach the run.
 */
export function applyAgentModelDefaults(
  context: LocalSettings["context"],
  defaults: AgentModelDefaults,
): LocalSettings["context"] {
  const next = { ...context };
  if (defaults.model) {
    next.model_name = defaults.model;
  }
  if (defaults.thinking_enabled === false) {
    next.mode = "flash";
    next.reasoning_effort = "minimal";
  } else if (defaults.thinking_enabled && context.mode === "flash") {
    next.mode = "thinking";
    next.reasoning_effort = "low";
  }
  if (defaults.reasoning_effort) {
    next.reasoning_effort = defaults.reasoning_effort;
  }
  return next;
}

function mergeLocalSettings(settings?: Partial<LocalSettings>): LocalSettings {
  return {
    ...DEFAULT_LOCAL_SETTINGS,
    context: {
      ...DEFAULT_LOCAL_SETTINGS.context,
      ...settings?.context,
    },
    tokenUsage: {
      ...DEFAULT_LOCAL_SETTINGS.tokenUsage,
      ...settings?.tokenUsage,
    },
    notification: {
      ...DEFAULT_LOCAL_SETTINGS.notification,
      ...settings?.notification,
    },
  };
}

function getThreadModelStorageKey(threadId: string): string {
  return `${THREAD_MODEL_KEY_PREFIX}${threadId}`;
}

export function getThreadModelName(threadId: string): string | undefined {
  if (!isBrowser()) {
    return undefined;
  }
  const key = getThreadModelStorageKey(threadId);
  const value = localStorage.getItem(key);
  if (value !== null) {
    return value;
  }
  return undefined;
}

export function saveThreadModelName(
  threadId: string,
  modelName: string | undefined,
) {
  if (!isBrowser()) {
    return;
  }
  const key = getThreadModelStorageKey(threadId);
  if (!modelName) {
    localStorage.removeItem(key);
    return;
  }
  localStorage.setItem(key, modelName);
}

export function applyThreadModelOverride(
  settings: LocalSettings,
  threadModelName: string | undefined,
): LocalSettings {
  if (!threadModelName) {
    return settings;
  }
  return {
    ...settings,
    context: {
      ...settings.context,
      model_name: threadModelName,
    },
  };
}

export function getLocalSettings(): LocalSettings {
  if (!isBrowser()) {
    return DEFAULT_LOCAL_SETTINGS;
  }
  const json = localStorage.getItem(LOCAL_SETTINGS_KEY);
  try {
    if (json) {
      const settings = JSON.parse(json) as Partial<LocalSettings>;
      return mergeLocalSettings(settings);
    }
  } catch {}
  return DEFAULT_LOCAL_SETTINGS;
}

export function saveLocalSettings(settings: LocalSettings) {
  if (!isBrowser()) {
    return;
  }
  localStorage.setItem(LOCAL_SETTINGS_KEY, JSON.stringify(settings));
}

export function hasSeenAgentCreateSaveHint(): boolean {
  if (!isBrowser()) {
    return false;
  }
  if (localStorage.getItem(AGENT_CREATE_SAVE_HINT_KEY) === "1") {
    return true;
  }
  return false;
}

export function markAgentCreateSaveHintSeen() {
  if (!isBrowser()) {
    return;
  }
  localStorage.setItem(AGENT_CREATE_SAVE_HINT_KEY, "1");
}
