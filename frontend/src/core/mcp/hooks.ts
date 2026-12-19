import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import {
  createMCPServers,
  deleteMCPServer,
  loadMCPConfig,
  MCPConfigRequestError,
  updateMCPServer,
} from "./api";
import type { MCPConfig, MCPServerConfig } from "./types";

export function useMCPConfig() {
  const { data, isLoading, error } = useQuery({
    queryKey: ["mcpConfig"],
    queryFn: () => loadMCPConfig(),
    retry: (count, error) =>
      !(error instanceof MCPConfigRequestError) && count < 3,
  });
  return { config: data, isLoading, error };
}

export type MCPServerChange =
  | { operation: "create"; servers: Record<string, MCPServerConfig> }
  | { operation: "update"; serverName: string; server: MCPServerConfig }
  | { operation: "delete"; serverName: string };

export function applyMCPServerChange(
  change: MCPServerChange,
): Promise<MCPConfig> {
  switch (change.operation) {
    case "create":
      return createMCPServers(change.servers);
    case "update":
      return updateMCPServer(change.serverName, change.server);
    case "delete":
      return deleteMCPServer(change.serverName);
  }
}

/** Adds, replaces or deletes servers; every other server stays untouched. */
export function useMCPServerMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: applyMCPServerChange,
    onSuccess: (config) => {
      queryClient.setQueryData(["mcpConfig"], config);
    },
    onError: (error) => {
      toast.error(error.message);
    },
  });
}
