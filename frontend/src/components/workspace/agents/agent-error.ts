import { AgentInUseError, AgentsApiDisabledError } from "@/core/agents/api";
import type { Translations } from "@/core/i18n/locales/types";

/** Why a change to an agent was refused, in the user's language where known. */
export function agentErrorText(error: unknown, t: Translations): string {
  if (error instanceof AgentInUseError) {
    const m = t.agents.manage;
    const reasons = [
      ...(error.items.length > 0 ? [m.inUseItems(error.items.join(", "))] : []),
      ...(error.teams.length > 0 ? [m.inUseTeams(error.teams.join(", "))] : []),
    ];
    if (reasons.length > 0) return reasons.join("; ");
  }
  if (error instanceof AgentsApiDisabledError)
    return t.agents.nameStepApiDisabledError;
  return error instanceof Error ? error.message : String(error);
}
