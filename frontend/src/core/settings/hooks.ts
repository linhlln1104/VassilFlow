import { useCallback, useMemo, useState, useSyncExternalStore } from "react";

import {
  DEFAULT_LOCAL_SETTINGS,
  applyAgentModelDefaults,
  applyThreadModelOverride,
  hasAgentModelDefaults,
  type AgentModelDefaults,
  type LocalSettings,
} from "./local";
import {
  getBaseSettingsSnapshot,
  getThreadModelSnapshot,
  subscribe,
  updateLocalSettings,
  updateThreadModel,
  updateThreadSettings,
  type LocalSettingsSetter,
} from "./store";

export function useLocalSettings(): [LocalSettings, LocalSettingsSetter] {
  const settings = useSyncExternalStore(
    subscribe,
    getBaseSettingsSnapshot,
    () => DEFAULT_LOCAL_SETTINGS,
  );

  const setSettings = useCallback<LocalSettingsSetter>((key, value) => {
    updateLocalSettings(key, value);
  }, []);

  return [settings, setSettings];
}

/**
 * Settings for one thread. With `agentDefaults`, the chat starts from what is
 * saved on the agent, and choices made in it stay out of the settings shared
 * with other chats.
 */
export function useThreadSettings(
  threadId: string,
  agentDefaults?: AgentModelDefaults | null,
): [LocalSettings, LocalSettingsSetter] {
  const baseSettings = useSyncExternalStore(
    subscribe,
    getBaseSettingsSnapshot,
    () => DEFAULT_LOCAL_SETTINGS,
  );

  const threadModelName = useSyncExternalStore(
    subscribe,
    () => getThreadModelSnapshot(threadId),
    () => undefined,
  );

  const [agentChatChoice, setAgentChatChoice] = useState<{
    threadId: string;
    context: LocalSettings["context"];
  } | null>(null);

  const settings = useMemo(() => {
    if (!hasAgentModelDefaults(agentDefaults)) {
      return applyThreadModelOverride(baseSettings, threadModelName);
    }
    if (agentChatChoice?.threadId === threadId) {
      return { ...baseSettings, context: agentChatChoice.context };
    }
    return applyThreadModelOverride(
      {
        ...baseSettings,
        context: applyAgentModelDefaults(baseSettings.context, agentDefaults),
      },
      threadModelName,
    );
  }, [agentChatChoice, agentDefaults, baseSettings, threadId, threadModelName]);

  const setSettings = useCallback<LocalSettingsSetter>(
    (key, value) => {
      if (key === "context" && hasAgentModelDefaults(agentDefaults)) {
        const context = { ...settings.context, ...value };
        setAgentChatChoice({ threadId, context });
        updateThreadModel(threadId, context.model_name);
        return;
      }
      updateThreadSettings(threadId, key, value);
    },
    [agentDefaults, settings.context, threadId],
  );

  return [settings, setSettings];
}
