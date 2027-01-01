import { useQuery } from "@tanstack/react-query";
import { useContext } from "react";

import { fetch } from "@/core/api/fetcher";
import { AuthQueryScopeContext } from "@/core/auth/query-scope";
import { getBackendBaseURL } from "@/core/config";
import { fetchFeatures } from "@/core/features/api";
import {
  extractHitlApprovalRequests,
  type HitlApprovalRequest,
  type HitlApprovalResponse,
} from "@/core/messages/human-input";

export type ApprovalMode = "ask" | "auto" | "full";

export function useToolApprovalFeature(enabled = true) {
  const account = useContext(AuthQueryScopeContext);
  return useQuery({
    queryKey: ["features", "tool_approval", account],
    queryFn: async () => (await fetchFeatures()).tool_approval ?? null,
    enabled,
    retry: false,
    staleTime: 60_000,
  });
}

export const approvalsKey = (threadId: string, account: unknown) =>
  ["tool-approvals", account, threadId] as const;

async function checked(response: Response) {
  if (!response.ok) {
    const body: unknown = await response.json().catch(() => null);
    const detail =
      body && typeof body === "object" && "detail" in body ? body.detail : null;
    throw new Error(
      typeof detail === "string"
        ? detail
        : `Approval request failed (${response.status})`,
    );
  }
  return response;
}

export async function fetchToolApprovals(
  threadId: string,
  signal?: AbortSignal,
) {
  const response = await checked(
    await fetch(
      `${getBackendBaseURL()}/api/threads/${encodeURIComponent(threadId)}/tool-approvals`,
      { signal },
    ),
  );
  const body = (await response.json()) as {
    requests?: unknown;
    grants?: unknown[];
  };
  return {
    requests: extractHitlApprovalRequests(body.requests),
    grantCount: Array.isArray(body.grants) ? body.grants.length : 0,
  };
}

export async function submitLiveApproval(
  threadId: string,
  request: HitlApprovalRequest,
  responses: HitlApprovalResponse[],
) {
  if (!request.run_id || request.transport !== "live")
    throw new Error("Missing live approval identity");
  await checked(
    await fetch(
      `${getBackendBaseURL()}/api/threads/${encodeURIComponent(threadId)}/runs/${encodeURIComponent(request.run_id)}/tool-approvals/${encodeURIComponent(request.request_id)}`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ responses }),
      },
    ),
  );
}

export async function revokeThreadGrants(threadId: string) {
  await checked(
    await fetch(
      `${getBackendBaseURL()}/api/threads/${encodeURIComponent(threadId)}/tool-approvals/grants`,
      { method: "DELETE" },
    ),
  );
}

export function combineNativeApprovals(
  requests: HitlApprovalRequest[],
): HitlApprovalRequest[] {
  if (requests.length < 2) return requests;
  const first = requests[0]!;
  return [
    {
      ...first,
      actions: requests.flatMap((request) => request.actions),
      pending_tool_call_ids: requests.flatMap(
        (request) => request.pending_tool_call_ids,
      ),
      allowed_decisions: sharedDecisions(requests),
    },
  ];
}

/** A web lookup says so on its action, so one is enough to keep that choice. */
function sharedDecisions(requests: HitlApprovalRequest[]) {
  const shared = requests[0]!.allowed_decisions.filter(
    (decision) =>
      decision !== "approve_web" &&
      requests.every((request) => request.allowed_decisions.includes(decision)),
  );
  return requests.some((request) =>
    request.allowed_decisions.includes("approve_web"),
  )
    ? [...shared, "approve_web" as const]
    : shared;
}

/**
 * Subagents that work at the same time each ask for themselves. One card shows
 * what they ask, so that ten lookups do not take ten answers.
 */
export function combineLiveApprovals(
  requests: readonly HitlApprovalRequest[],
): readonly HitlApprovalRequest[] {
  const seen = new Set<string>();
  const joined: HitlApprovalRequest[] = [];
  const rest: HitlApprovalRequest[] = [];
  for (const request of requests) {
    const ids = request.actions.map((action) => action.tool_call_id);
    const fits =
      request.transport === "live" &&
      (joined[0] === undefined || joined[0].run_id === request.run_id) &&
      request.actions.every(
        (action) => action.source?.kind !== "windows_project",
      ) &&
      // Some models number their calls anew for every subagent.
      !ids.some((id) => seen.has(id));
    if (!fits) {
      rest.push(request);
      continue;
    }
    ids.forEach((id) => seen.add(id));
    joined.push(request);
  }
  if (joined.length < 2) return requests;
  return [
    ...rest,
    {
      ...joined[0]!,
      actions: joined.flatMap((request) => request.actions),
      pending_tool_call_ids: joined.flatMap(
        (request) => request.pending_tool_call_ids,
      ),
      allowed_decisions: sharedDecisions(joined),
      parts: joined,
    },
  ];
}

/** Answer every request behind a card. */
export async function submitApprovalParts(
  request: HitlApprovalRequest,
  responses: HitlApprovalResponse[],
  submit: (
    part: HitlApprovalRequest,
    responses: HitlApprovalResponse[],
  ) => Promise<boolean>,
): Promise<boolean> {
  if (!request.parts) return submit(request, responses);
  const answers = request.parts.map((part) => ({
    part,
    responses: responses.filter((response) =>
      part.actions.some((action) => action.request_id === response.request_id),
    ),
  }));
  const allowsWeb = (answer: (typeof answers)[number]) =>
    answer.responses.some((response) => response.option_id === "approve_web");
  const results = await Promise.all(
    answers
      .filter((answer) => !allowsWeb(answer))
      .map((answer) => submit(answer.part, answer.responses)),
  );
  // The server lets the other waiting lookups go on once one answer allows them all.
  const web = answers.find(allowsWeb);
  if (web) results.push(await submit(web.part, web.responses));
  return results.every(Boolean);
}
