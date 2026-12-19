import { fetch } from "@/core/api/fetcher";
import { getBackendBaseURL } from "@/core/config";

import type { MCPConfig, MCPServerConfig } from "./types";

export class MCPConfigRequestError extends Error {
  readonly status: number;
  constructor(status: number, message: string) {
    super(message);
    this.name = "MCPConfigRequestError";
    this.status = status;
  }
  get isAdminRequired(): boolean {
    return this.status === 403;
  }
}

async function readErrorDetail(
  response: Response,
  fallback: string,
): Promise<string> {
  const error = (await response.json().catch(() => ({}))) as {
    detail?: unknown;
  };
  return typeof error.detail === "string" ? error.detail : fallback;
}

export async function loadMCPConfig() {
  const response = await fetch(`${getBackendBaseURL()}/api/mcp/config`);
  if (!response.ok) {
    throw new MCPConfigRequestError(
      response.status,
      await readErrorDetail(response, "Failed to load MCP configuration"),
    );
  }
  return response.json() as Promise<MCPConfig>;
}

async function mutateMCPConfig(
  path: string,
  method: "POST" | "PUT" | "DELETE",
  fallback: string,
  body?: unknown,
) {
  const response = await fetch(`${getBackendBaseURL()}${path}`, {
    method,
    ...(body === undefined
      ? {}
      : {
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        }),
  });
  if (!response.ok) {
    throw new MCPConfigRequestError(
      response.status,
      await readErrorDetail(response, fallback),
    );
  }
  return response.json() as Promise<MCPConfig>;
}

export function createMCPServers(servers: Record<string, MCPServerConfig>) {
  return mutateMCPConfig(
    "/api/mcp/config/servers",
    "POST",
    "Failed to add MCP servers",
    { mcp_servers: servers },
  );
}

export function updateMCPServer(serverName: string, server: MCPServerConfig) {
  return mutateMCPConfig(
    "/api/mcp/config/server",
    "PUT",
    "Failed to update MCP server",
    { server_name: serverName, server },
  );
}

export function deleteMCPServer(serverName: string) {
  return mutateMCPConfig(
    `/api/mcp/config/servers/${encodeURIComponent(serverName)}`,
    "DELETE",
    "Failed to delete MCP server",
  );
}
