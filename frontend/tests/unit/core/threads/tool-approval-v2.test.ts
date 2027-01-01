import { describe, expect, it } from "@rstest/core";

import {
  createHitlApprovalResponses,
  parseHitlApprovalRequest,
  type HitlApprovalRequest,
} from "@/core/messages/human-input";
import {
  combineLiveApprovals,
  submitApprovalParts,
} from "@/core/threads/tool-approvals";

describe("tool approval v2", () => {
  it("preserves the exact editable operation and live child routing", () => {
    const request = parseHitlApprovalRequest({
      kind: "hitl_approval",
      version: 2,
      request_id: "review",
      transport: "live",
      run_id: "run",
      actions: [
        {
          request_id: "review",
          tool_call_id: "call",
          tool_name: "send_email",
          args_summary: { recipient: "a@example.test" },
          args: { recipient: "a@example.test" },
          args_schema: { type: "object" },
          fingerprint: "fingerprint",
          grant_allowed: true,
        },
      ],
      allowed_decisions: ["approve", "approve_thread", "reject", "edit"],
      pending_tool_call_ids: ["call"],
    });
    expect(request?.transport).toBe("live");
    expect(request?.actions[0]?.args).toEqual({ recipient: "a@example.test" });
    expect(
      createHitlApprovalResponses(request!, { call: "edit" }, "", {
        call: { recipient: "b@example.test" },
      })?.[0]?.args,
    ).toEqual({ recipient: "b@example.test" });
  });

  it("does not accept malformed live routing", () => {
    expect(
      parseHitlApprovalRequest({
        kind: "hitl_approval",
        version: 2,
        transport: "live",
      }),
    ).toBeNull();
  });
});

describe("approvals of several subagents", () => {
  const live = (id: string, tool = "web_search"): HitlApprovalRequest => {
    const web = tool === "web_search";
    return parseHitlApprovalRequest({
      kind: "hitl_approval",
      version: 2,
      request_id: id,
      transport: "live",
      run_id: "run",
      actions: [
        {
          request_id: id,
          tool_call_id: `call-${id}`,
          tool_name: tool,
          args_summary: {},
          args: { query: id },
          args_schema: { type: "object" },
          fingerprint: id,
          web_grant_allowed: web,
        },
      ],
      allowed_decisions: [
        "approve",
        "reject",
        "edit",
        ...(web ? ["approve_web"] : []),
      ],
      pending_tool_call_ids: [`call-${id}`],
    })!;
  };

  it("shares one card, except for calls with the same id or of another run", () => {
    const twin = { ...live("d"), actions: live("a").actions };
    const other = { ...live("e"), run_id: "other" };
    const requests = [live("a"), live("b"), live("c", "bash"), twin, other];
    const cards = combineLiveApprovals(requests);
    expect(cards).toHaveLength(3);
    const card = cards.at(-1)!;
    expect(card.parts?.map((part) => part.request_id)).toEqual(["a", "b", "c"]);
    expect(card.allowed_decisions).toContain("approve_web");
    expect(combineLiveApprovals([live("a")])).toEqual([live("a")]);
  });

  it("sends refusals first and allows all lookups with one answer", async () => {
    const [card] = combineLiveApprovals([live("a"), live("b"), live("c")]);
    const responses = createHitlApprovalResponses(card!, {
      "call-a": "approve_web",
      "call-b": "reject",
      "call-c": "approve_web",
    })!;
    const sent: string[] = [];
    const accepted = await submitApprovalParts(
      card!,
      responses,
      async (part, own) => {
        await Promise.resolve();
        sent.push(`${part.request_id}:${own[0]!.option_id}`);
        return true;
      },
    );
    // The server releases c once a has allowed them all.
    expect(sent).toEqual(["b:reject", "a:approve_web"]);
    expect(accepted).toBe(true);
    expect(
      await submitApprovalParts(card!, responses, () => Promise.resolve(false)),
    ).toBe(false);
  });
});
