import type { Translations } from "../i18n/locales";

/**
 * Custom stream event written by the lead agent's progress guard
 * (backend/docs/PROGRESS_GUARD.md). The payload holds counts only.
 */
export type ProgressGuardEvent =
  | {
      type: "progress_guard";
      kind: "step_budget_wrap_up";
      remaining_model_calls: number;
    }
  | {
      type: "progress_guard";
      kind: "step_budget_final";
      remaining_model_calls: number;
    }
  | {
      type: "progress_guard";
      kind: "research_stall";
      level: number;
      streak: number;
      redundant_reads: number;
      mode: "nudge" | "observe";
    }
  | {
      type: "progress_guard";
      kind: "argument_repetition";
      tool: string;
      period: number;
      repeats: number;
      coverage: number;
    };

export type ProgressGuardNotice = {
  severity: "info" | "warning";
  message: string;
};

function nonNegativeInteger(value: unknown): number | null {
  return typeof value === "number" && Number.isInteger(value) && value >= 0
    ? value
    : null;
}

/**
 * Turn a progress-guard event into a localized notice, or null when the event
 * is malformed or is not meant for the user (observe mode records only).
 * The event is model-adjacent server data, so every field is narrowed.
 */
export function progressGuardNotice(
  event: unknown,
  t: Translations,
): ProgressGuardNotice | null {
  if (typeof event !== "object" || event === null) return null;
  const e = event as Record<string, unknown>;
  if (e.type !== "progress_guard") return null;
  const text = t.conversation.progressGuard;
  switch (e.kind) {
    case "step_budget_wrap_up": {
      const remaining = nonNegativeInteger(e.remaining_model_calls);
      return remaining === null
        ? null
        : { severity: "info", message: text.wrapUp(remaining) };
    }
    case "step_budget_final":
      return { severity: "warning", message: text.finalReport };
    case "research_stall": {
      if (e.mode !== "nudge") return null;
      const streak = nonNegativeInteger(e.streak);
      if (streak === null) return null;
      const redundant = nonNegativeInteger(e.redundant_reads) ?? 0;
      return {
        severity: e.level === 2 ? "warning" : "info",
        message:
          e.level === 2
            ? text.researchStallEscalated(streak)
            : text.researchStall(streak, redundant),
      };
    }
    case "argument_repetition": {
      const tool =
        typeof e.tool === "string" && e.tool.trim()
          ? e.tool.trim().slice(0, 64)
          : "tool";
      return { severity: "warning", message: text.argumentRepetition(tool) };
    }
    default:
      return null;
  }
}
