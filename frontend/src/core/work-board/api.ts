import { parseGatewayApiError, throwGatewayApiError } from "@/core/api/errors";
import { fetch } from "@/core/api/fetcher";
import { getBackendBaseURL } from "@/core/config";

import { stringList } from "./board";
import type {
  AgentRoster,
  AgentTeam,
  AgentTeamPayload,
  WorkInbox,
  WorkItem,
  WorkItemCreatePayload,
  WorkItemDetail,
  WorkItemList,
  WorkItemUpdatePayload,
} from "./types";

const JSON_HEADERS = { "Content-Type": "application/json" };

function workUrl(path: string): string {
  return `${getBackendBaseURL()}/api/work${path}`;
}

function itemUrl(itemId: string, suffix = ""): string {
  return workUrl(`/items/${encodeURIComponent(itemId)}${suffix}`);
}

function teamUrl(teamId: string): string {
  return workUrl(`/teams/${encodeURIComponent(teamId)}`);
}

// Every failure goes through `throwGatewayApiError`, so callers read the
// server's `detail` from `GatewayApiError.message`.

async function readJson<T>(response: Response, fallback: string): Promise<T> {
  if (!response.ok) {
    await throwGatewayApiError(response, `${fallback}: ${response.statusText}`);
  }
  return (await response.json()) as T;
}

export async function fetchWorkItems(
  projectId?: string | null,
): Promise<WorkItemList> {
  const query = projectId
    ? `?${new URLSearchParams({ project_id: projectId })}`
    : "";
  const body = await readJson<Partial<WorkItemList>>(
    await fetch(workUrl(`/items${query}`)),
    "Failed to load work items",
  );
  return {
    items: Array.isArray(body.items) ? body.items : [],
    agents_working:
      typeof body.agents_working === "number" ? body.agents_working : 0,
  };
}

export async function fetchWorkItem(itemId: string): Promise<WorkItemDetail> {
  const body = await readJson<WorkItemDetail>(
    await fetch(itemUrl(itemId)),
    "Failed to load the work item",
  );
  return {
    ...body,
    subtasks: Array.isArray(body.subtasks) ? body.subtasks : [],
  };
}

export async function createWorkItem(
  payload: WorkItemCreatePayload,
): Promise<WorkItem> {
  return readJson<WorkItem>(
    await fetch(workUrl("/items"), {
      method: "POST",
      headers: JSON_HEADERS,
      body: JSON.stringify(payload),
    }),
    "Failed to create the work item",
  );
}

export async function updateWorkItem(
  itemId: string,
  payload: WorkItemUpdatePayload,
): Promise<WorkItem> {
  return readJson<WorkItem>(
    await fetch(itemUrl(itemId), {
      method: "PATCH",
      headers: JSON_HEADERS,
      body: JSON.stringify(payload),
    }),
    "Failed to update the work item",
  );
}

export async function deleteWorkItem(itemId: string): Promise<void> {
  const response = await fetch(itemUrl(itemId), { method: "DELETE" });
  if (!response.ok) {
    await throwGatewayApiError(
      response,
      `Failed to delete the work item: ${response.statusText}`,
    );
  }
}

/**
 * Starts an item or approves a proposal; `acceptance` also sets whether its
 * result waits for the user, and `after` which unfinished items it waits for
 * first. An empty list starts it now.
 */
export async function startWorkItem(
  itemId: string,
  { acceptance, after }: { acceptance?: boolean; after?: string[] } = {},
): Promise<WorkItem> {
  return readJson<WorkItem>(
    await fetch(itemUrl(itemId, "/start"), {
      method: "POST",
      ...(acceptance === undefined && after === undefined
        ? {}
        : {
            headers: JSON_HEADERS,
            body: JSON.stringify({ acceptance, after }),
          }),
    }),
    "Failed to start the work item",
  );
}

export async function stopWorkItem(itemId: string): Promise<WorkItem> {
  return readJson<WorkItem>(
    await fetch(itemUrl(itemId, "/stop"), { method: "POST" }),
    "Failed to stop the work item",
  );
}

/**
 * Accepting would overwrite files that the user changed in the chat since the
 * item started. Nothing was copied; `keepBoth` saves the item's version of
 * them in a folder of its own.
 */
export class WorkFilesChangedError extends Error {
  readonly files: readonly string[];

  constructor(message: string, files: readonly string[]) {
    super(message);
    this.name = "WorkFilesChangedError";
    this.files = files;
  }
}

export async function acceptWorkItem(
  itemId: string,
  { keepBoth = false }: { keepBoth?: boolean } = {},
): Promise<WorkItem> {
  const response = await fetch(itemUrl(itemId, "/accept"), {
    method: "POST",
    headers: JSON_HEADERS,
    body: JSON.stringify({ keep_both: keepBoth }),
  });
  if (response.ok) return (await response.json()) as WorkItem;
  const body: unknown = await response.json().catch(() => null);
  const error = parseGatewayApiError(
    body,
    response.status,
    `Failed to accept the result: ${response.statusText}`,
  );
  if (error.code === "files_changed") {
    const files = (body as { detail: { files?: unknown } }).detail.files;
    throw new WorkFilesChangedError(error.message, stringList(files));
  }
  throw error;
}

export async function redoWorkItem(
  itemId: string,
  notes: string,
): Promise<WorkItem> {
  return readJson<WorkItem>(
    await fetch(itemUrl(itemId, "/redo"), {
      method: "POST",
      headers: JSON_HEADERS,
      body: JSON.stringify({ notes }),
    }),
    "Failed to run the item again",
  );
}

/** Runs the finished result now; the answer can take minutes. */
export async function runWorkChecks(itemId: string): Promise<WorkItem> {
  return readJson<WorkItem>(
    await fetch(itemUrl(itemId, "/checks"), { method: "POST" }),
    "Failed to run the result",
  );
}

/** Takes a blocked part as it is; answers with the item it belongs to. */
export async function takeWorkPart(partId: string): Promise<WorkItem> {
  return readJson<WorkItem>(
    await fetch(itemUrl(partId, "/take"), { method: "POST" }),
    "Failed to take the part as it is",
  );
}

export async function declineWorkItem(itemId: string): Promise<WorkItem> {
  return readJson<WorkItem>(
    await fetch(itemUrl(itemId, "/decline"), { method: "POST" }),
    "Failed to drop the item",
  );
}

export async function fetchAgentTeams(): Promise<AgentTeam[]> {
  const body = await readJson<{ teams?: AgentTeam[] }>(
    await fetch(workUrl("/teams")),
    "Failed to load teams",
  );
  return Array.isArray(body.teams) ? body.teams : [];
}

export async function createAgentTeam(
  payload: AgentTeamPayload,
): Promise<AgentTeam> {
  return readJson<AgentTeam>(
    await fetch(workUrl("/teams"), {
      method: "POST",
      headers: JSON_HEADERS,
      body: JSON.stringify(payload),
    }),
    "Failed to create the team",
  );
}

export async function updateAgentTeam(
  teamId: string,
  payload: Partial<AgentTeamPayload>,
): Promise<AgentTeam> {
  return readJson<AgentTeam>(
    await fetch(teamUrl(teamId), {
      method: "PATCH",
      headers: JSON_HEADERS,
      body: JSON.stringify(payload),
    }),
    "Failed to update the team",
  );
}

export async function deleteAgentTeam(teamId: string): Promise<void> {
  const response = await fetch(teamUrl(teamId), { method: "DELETE" });
  if (!response.ok) {
    await throwGatewayApiError(
      response,
      `Failed to delete the team: ${response.statusText}`,
    );
  }
}

export async function fetchAgentRoster(): Promise<AgentRoster> {
  const body = await readJson<Partial<AgentRoster>>(
    await fetch(workUrl("/agents")),
    "Failed to load agents",
  );
  return {
    agents: Array.isArray(body.agents) ? body.agents : [],
    default_agent: body.default_agent,
  };
}

export async function fetchWorkInbox(): Promise<WorkInbox> {
  const body = await readJson<Partial<WorkInbox>>(
    await fetch(workUrl("/inbox")),
    "Failed to load the inbox",
  );
  return { entries: Array.isArray(body.entries) ? body.entries : [] };
}

/** Leaves the question of that run out of the inbox; null shows it again. */
export async function hideInboxChat(
  threadId: string,
  runId: string | null,
): Promise<void> {
  const response = await fetch(
    workUrl(`/inbox/chats/${encodeURIComponent(threadId)}/hidden`),
    {
      method: "PUT",
      headers: JSON_HEADERS,
      body: JSON.stringify({ run_id: runId }),
    },
  );
  if (!response.ok) {
    await throwGatewayApiError(
      response,
      `Failed to change the inbox: ${response.statusText}`,
    );
  }
}
