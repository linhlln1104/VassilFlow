import { fetch } from "@/core/api/fetcher";
import { getBackendBaseURL } from "@/core/config";
export { fetchAgentsApiEnabled } from "@/core/features/api";

import { productOf } from "./catalog";
import type {
  Agent,
  AgentCatalog,
  AgentDraft,
  AgentPackage,
  AgentProductMetadata,
  CatalogAgent,
  CreateAgentRequest,
  UpdateAgentRequest,
} from "./types";

const BACKEND_UNAVAILABLE_STATUSES = new Set([502, 503, 504]);

export class AgentNameCheckError extends Error {
  constructor(
    message: string,
    public readonly reason: "backend_unreachable" | "request_failed",
    /**
     * Raw backend `detail` string when the failure came from a backend
     * response carrying one. `null` when no detail was provided (e.g.
     * network-layer failure, empty response body, unparseable body) — in
     * which case `message` is a generated fallback like "Failed to check
     * agent name: Bad Gateway" and the UI should prefer its own localized
     * fallback instead of surfacing the generated string.
     */
    public readonly detail: string | null = null,
  ) {
    super(message);
    this.name = "AgentNameCheckError";
  }
}

export class AgentsApiDisabledError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "AgentsApiDisabledError";
  }
}

/** The server keeps the agent, because work or a team on the board needs it. */
export class AgentInUseError extends Error {
  constructor(
    message: string,
    /** Keys of the open items that it works on or reviews. */
    public readonly items: string[],
    /** Names of the teams that it leads or reviews for. */
    public readonly teams: string[],
  ) {
    super(message);
    this.name = "AgentInUseError";
  }
}

function textList(value: unknown): string[] {
  return Array.isArray(value)
    ? value.filter((entry): entry is string => typeof entry === "string")
    : [];
}

/** The words of an error body: a text, `{message}`, or validation issues. */
function detailText(detail: unknown): string | null {
  if (typeof detail === "string") return detail.trim() || null;
  if (Array.isArray(detail)) {
    const messages = detail
      .map((issue: unknown) => (issue as { msg?: unknown } | null)?.msg)
      .filter((msg): msg is string => typeof msg === "string" && !!msg.trim());
    return messages.join("; ") || null;
  }
  const message = (detail as { message?: unknown } | null | undefined)?.message;
  return typeof message === "string" && message.trim() ? message : null;
}

async function errorDetail(res: Response): Promise<unknown> {
  const body = (await res.json().catch(() => null)) as {
    detail?: unknown;
  } | null;
  return body?.detail;
}

function isAgentsApiDisabledDetail(detail: string | undefined): boolean {
  return typeof detail === "string" && detail.includes("agents_api.enabled");
}

type AgentProductWire = Omit<
  Partial<AgentProductMetadata>,
  "launch" | "management"
> & {
  launch?: Partial<AgentProductMetadata["launch"]>;
  management?: Partial<AgentProductMetadata["management"]>;
};

type AgentWire = Omit<Agent, "product"> & {
  product?: AgentProductWire;
};

function normalizeAgent(agent: AgentWire): CatalogAgent {
  const fallback = productOf({ ...agent, product: undefined });
  const product = agent.product;
  return {
    ...agent,
    product: product
      ? {
          ...fallback,
          ...product,
          required_tools: product.required_tools ?? [],
          missing_requirements: product.missing_requirements ?? [],
          degraded_requirements: product.degraded_requirements ?? [],
          readiness: product.readiness ?? [],
          data_access: product.data_access ?? [],
          starter_prompts: product.starter_prompts ?? [],
          chat_extension: product.chat_extension ?? null,
          launch: { ...fallback.launch, ...product.launch },
          management: { ...fallback.management, ...product.management },
        }
      : fallback,
  };
}

export async function listAgents(): Promise<Agent[]> {
  const res = await fetch(`${getBackendBaseURL()}/api/agents`);
  if (!res.ok) throw new Error(`Failed to load agents: ${res.statusText}`);
  const data = (await res.json()) as { agents: Agent[] };
  return data.agents;
}

export async function listAgentCatalog(): Promise<AgentCatalog> {
  const res = await fetch(`${getBackendBaseURL()}/api/agent-catalog`);
  if (!res.ok) {
    throw new Error(`Failed to load Agent catalog: ${res.statusText}`);
  }
  const data = (await res.json()) as {
    agents: AgentWire[];
    custom_agent_management_enabled?: boolean;
  };
  return {
    agents: data.agents.map(normalizeAgent),
    custom_agent_management_enabled:
      data.custom_agent_management_enabled ?? true,
  };
}

export async function listAgentToolGroups(): Promise<string[]> {
  const res = await fetch(`${getBackendBaseURL()}/api/agent-tool-groups`);
  if (!res.ok) {
    throw new Error(`Failed to load agent tool groups: ${res.statusText}`);
  }
  const data = (await res.json()) as { tool_groups: string[] };
  return data.tool_groups;
}

export async function getAgent(name: string): Promise<Agent> {
  const res = await fetch(`${getBackendBaseURL()}/api/agents/${name}`);
  if (!res.ok) throw new Error(`Agent '${name}' not found`);
  return res.json() as Promise<Agent>;
}

export async function createAgent(request: CreateAgentRequest): Promise<Agent> {
  const res = await fetch(`${getBackendBaseURL()}/api/agents`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(request),
  });
  if (!res.ok) {
    const detail = detailText(await errorDetail(res));
    if (detail && isAgentsApiDisabledDetail(detail)) {
      throw new AgentsApiDisabledError(detail);
    }
    throw new Error(detail ?? `Failed to create agent: ${res.statusText}`);
  }
  return res.json() as Promise<Agent>;
}

/** Suggest a name, a description and instructions; nothing is saved. */
export async function draftAgent(
  text: string,
  modelName: string | null,
): Promise<AgentDraft> {
  const res = await fetch(`${getBackendBaseURL()}/api/agents/draft`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text, model_name: modelName }),
  });
  if (!res.ok) {
    throw new Error(
      detailText(await errorDetail(res)) ??
        `Failed to draft agent: ${res.statusText}`,
    );
  }
  return res.json() as Promise<AgentDraft>;
}

export async function exportAgentPackage(name: string): Promise<AgentPackage> {
  const res = await fetch(
    `${getBackendBaseURL()}/api/agents/${encodeURIComponent(name)}/export`,
  );
  if (!res.ok) {
    const err = (await res.json().catch(() => ({}))) as { detail?: string };
    throw new Error(err.detail ?? `Failed to export agent: ${res.statusText}`);
  }
  return res.json() as Promise<AgentPackage>;
}

export async function importAgentPackage(
  agentPackage: unknown,
  name?: string,
): Promise<Agent> {
  const query = name ? `?name=${encodeURIComponent(name)}` : "";
  const res = await fetch(`${getBackendBaseURL()}/api/agents/import${query}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(agentPackage),
  });
  if (!res.ok) {
    throw new Error(
      detailText(await errorDetail(res)) ??
        `Failed to import agent: ${res.statusText}`,
    );
  }
  return res.json() as Promise<Agent>;
}

export async function updateAgent(
  name: string,
  request: UpdateAgentRequest,
): Promise<Agent> {
  const res = await fetch(`${getBackendBaseURL()}/api/agents/${name}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(request),
  });
  if (!res.ok) {
    throw new Error(
      detailText(await errorDetail(res)) ??
        `Failed to update agent: ${res.statusText}`,
    );
  }
  return res.json() as Promise<Agent>;
}

export async function deleteAgent(name: string): Promise<void> {
  const res = await fetch(`${getBackendBaseURL()}/api/agents/${name}`, {
    method: "DELETE",
  });
  if (!res.ok) {
    const detail = await errorDetail(res);
    const message =
      detailText(detail) ?? `Failed to delete agent: ${res.statusText}`;
    const use = detail as {
      code?: unknown;
      items?: unknown;
      teams?: unknown;
    } | null;
    if (use?.code === "agent_in_use")
      throw new AgentInUseError(
        message,
        textList(use.items),
        textList(use.teams),
      );
    throw new Error(message);
  }
}

export async function checkAgentName(
  name: string,
): Promise<{ available: boolean; name: string }> {
  let res: Response;
  try {
    res = await fetch(
      `${getBackendBaseURL()}/api/agents/check?name=${encodeURIComponent(name)}`,
    );
  } catch {
    throw new AgentNameCheckError(
      "Could not reach the VassilFlow backend.",
      "backend_unreachable",
    );
  }

  if (!res.ok) {
    const err = (await res.json().catch(() => ({}))) as { detail?: string };
    if (isAgentsApiDisabledDetail(err.detail)) {
      throw new AgentsApiDisabledError(err.detail!);
    }
    if (BACKEND_UNAVAILABLE_STATUSES.has(res.status)) {
      throw new AgentNameCheckError(
        "Could not reach the VassilFlow backend.",
        "backend_unreachable",
      );
    }
    const backendDetail = typeof err.detail === "string" ? err.detail : null;
    throw new AgentNameCheckError(
      backendDetail ?? `Failed to check agent name: ${res.statusText}`,
      "request_failed",
      backendDetail,
    );
  }
  return res.json() as Promise<{ available: boolean; name: string }>;
}
