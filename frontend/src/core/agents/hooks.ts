import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useState } from "react";

import { WORK_BOARD_QUERY_KEY } from "@/core/work-board/hooks";

import {
  fetchAgentsApiEnabled,
  getAgent,
  importAgentPackage,
  listAgentCatalog,
  listAgentToolGroups,
} from "./api";
import {
  AGENT_PINS_CHANGED_EVENT,
  getPinnedAgentIdsKey,
  loadPinnedAgentIds,
  normalizePinnedAgentIds,
  savePinnedAgentIds,
} from "./catalog";
import {
  readCachedAgentsApiEnabled,
  resolveAgentsApiEnabled,
  writeCachedAgentsApiEnabled,
} from "./feature-cache";

export function useAgentsApiEnabled() {
  const { data, isPending } = useQuery({
    queryKey: ["features", "agents_api"],
    queryFn: () => fetchAgentsApiEnabled(),
    // Re-check on every mount so flipping config.yaml + revisiting the
    // agents section auto-enables the feature without a rebuild.
    staleTime: 0,
    refetchOnMount: true,
    retry: false,
  });

  // localStorage only exists in the browser, so read the last-known value
  // after mount (not during render). This keeps the first client render equal
  // to the server's (cache unknown → fail open), avoiding a hydration mismatch
  // on the non-loading-gated sidebar; the sticky value is applied on the next
  // render.
  const [cached, setCached] = useState<boolean | undefined>(undefined);
  useEffect(() => {
    setCached(readCachedAgentsApiEnabled());
  }, []);

  // Persist every definitive answer so a cold start during an /api/features
  // outage can fall back to it instead of failing open and re-introducing the
  // 403 storm (#3757).
  useEffect(() => {
    if (data !== undefined) {
      writeCachedAgentsApiEnabled(data);
      setCached(data);
    }
  }, [data]);

  // A live answer wins; otherwise stay on the last-known value (sticky) and
  // only fail open when nothing has ever been observed.
  return {
    enabled: resolveAgentsApiEnabled(data, cached),
    isLoading: isPending,
  };
}

// One catalog request serves the gallery, the pinned agents and the agent chat
// page. It also answers while custom-agent management is off, unlike /api/agents.
const AGENT_CATALOG_QUERY = {
  queryKey: ["agents", { catalog: true }],
  queryFn: () => listAgentCatalog(),
} as const;

export function useAgents() {
  const { data, isLoading, error } = useQuery(AGENT_CATALOG_QUERY);
  return {
    agents: data?.agents ?? [],
    customAgentManagementEnabled:
      data?.custom_agent_management_enabled ?? false,
    isLoading,
    error,
  };
}

export function useAgentPins(userId: string) {
  const [pinnedIds, setPinnedIds] = useState<string[]>([]);
  const storageKey = getPinnedAgentIdsKey(userId);

  useEffect(() => {
    setPinnedIds(loadPinnedAgentIds(userId));

    const handleStorage = (event: StorageEvent) => {
      if (event.key === storageKey) {
        setPinnedIds(loadPinnedAgentIds(userId));
      }
    };
    const handleLocalChange = (event: Event) => {
      const detail = (event as CustomEvent<{ key?: unknown; ids?: unknown }>)
        .detail;
      if (detail?.key === storageKey) {
        setPinnedIds(normalizePinnedAgentIds(detail.ids));
      }
    };

    window.addEventListener("storage", handleStorage);
    window.addEventListener(AGENT_PINS_CHANGED_EVENT, handleLocalChange);
    return () => {
      window.removeEventListener("storage", handleStorage);
      window.removeEventListener(AGENT_PINS_CHANGED_EVENT, handleLocalChange);
    };
  }, [storageKey, userId]);

  const updatePinnedIds = useCallback(
    (ids: string[]) => {
      const normalized = normalizePinnedAgentIds(ids);
      setPinnedIds(normalized);
      savePinnedAgentIds(userId, normalized);
    },
    [userId],
  );

  return { pinnedIds, updatePinnedIds };
}

export function useAgentToolGroups() {
  const { data, isLoading, error } = useQuery({
    queryKey: ["agent-tool-groups"],
    queryFn: () => listAgentToolGroups(),
  });
  return { toolGroups: data ?? [], isLoading, error };
}

export function useAgent(name: string | null | undefined) {
  const { data, isLoading, error } = useQuery({
    ...AGENT_CATALOG_QUERY,
    select: (catalog) =>
      catalog.agents.find((agent) => agent.name === name) ?? null,
    enabled: !!name,
  });
  return { agent: data ?? null, isLoading, error };
}

/**
 * One agent with its instructions, read anew for its form: a cached copy could
 * put back what somebody changed since.
 */
export function useAgentDefinition(name: string) {
  const query = useQuery({
    queryKey: ["agents", "definition", name],
    queryFn: () => getAgent(name),
    staleTime: 0,
    refetchOnMount: "always",
    refetchOnWindowFocus: false,
    retry: false,
  });
  return {
    agent: query.isFetchedAfterMount ? (query.data ?? null) : null,
    isLoading: !query.isFetchedAfterMount,
    error: query.error,
  };
}

/** Load the lists again that name an agent: the catalog, the roster and the teams. */
export function useRefreshAgents() {
  const queryClient = useQueryClient();
  return useCallback(() => {
    void queryClient.invalidateQueries({ queryKey: ["agents"] });
    void queryClient.invalidateQueries({ queryKey: WORK_BOARD_QUERY_KEY });
  }, [queryClient]);
}

export function useImportAgentPackage() {
  const refresh = useRefreshAgents();
  return useMutation({
    mutationFn: ({
      agentPackage,
      name,
    }: {
      agentPackage: unknown;
      name?: string;
    }) => importAgentPackage(agentPackage, name),
    onSuccess: refresh,
  });
}
