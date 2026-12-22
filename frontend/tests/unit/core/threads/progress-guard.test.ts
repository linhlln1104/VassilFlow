import { describe, expect, it } from "@rstest/core";

import { enUS, zhCN } from "@/core/i18n";
import { progressGuardNotice } from "@/core/threads/progress-guard";

describe("progressGuardNotice", () => {
  it("announces the step-budget wrap-up with the remaining calls", () => {
    const notice = progressGuardNotice(
      {
        type: "progress_guard",
        kind: "step_budget_wrap_up",
        remaining_model_calls: 3,
      },
      enUS,
    );
    expect(notice).toEqual({
      severity: "info",
      message: expect.stringContaining("about 3 model calls left"),
    });
  });

  it("warns when the last call becomes a report", () => {
    const notice = progressGuardNotice(
      {
        type: "progress_guard",
        kind: "step_budget_final",
        remaining_model_calls: 1,
      },
      zhCN,
    );
    expect(notice?.severity).toBe("warning");
    expect(notice?.message).toContain("步数预算");
  });

  it("describes research stalls by level and unchanged re-reads", () => {
    const first = progressGuardNotice(
      {
        type: "progress_guard",
        kind: "research_stall",
        level: 1,
        streak: 8,
        redundant_reads: 3,
        mode: "nudge",
      },
      enUS,
    );
    const second = progressGuardNotice(
      {
        type: "progress_guard",
        kind: "research_stall",
        level: 2,
        streak: 16,
        redundant_reads: 0,
        mode: "nudge",
      },
      enUS,
    );
    expect(first).toEqual({
      severity: "info",
      message: expect.stringContaining("3 of them unchanged"),
    });
    expect(second?.severity).toBe("warning");
    expect(second?.message).toContain("16 calls");
  });

  it("stays silent for observe mode and malformed events", () => {
    expect(
      progressGuardNotice(
        {
          type: "progress_guard",
          kind: "research_stall",
          level: 1,
          streak: 8,
          redundant_reads: 0,
          mode: "observe",
        },
        enUS,
      ),
    ).toBeNull();
    expect(
      progressGuardNotice(
        {
          type: "progress_guard",
          kind: "step_budget_wrap_up",
          remaining_model_calls: "3",
        },
        enUS,
      ),
    ).toBeNull();
    expect(progressGuardNotice({ type: "llm_retry" }, enUS)).toBeNull();
    expect(progressGuardNotice(null, enUS)).toBeNull();
    expect(
      progressGuardNotice({ type: "progress_guard", kind: "unknown" }, enUS),
    ).toBeNull();
  });

  it("names the rejected tool and bounds its length", () => {
    const notice = progressGuardNotice(
      {
        type: "progress_guard",
        kind: "argument_repetition",
        tool: "write_file",
        period: 40,
        repeats: 120,
        coverage: 98,
      },
      enUS,
    );
    expect(notice?.message).toContain("write_file call was rejected");
    const long = progressGuardNotice(
      {
        type: "progress_guard",
        kind: "argument_repetition",
        tool: "x".repeat(500),
      },
      enUS,
    );
    expect(long?.message.length).toBeLessThan(200);
  });
});
