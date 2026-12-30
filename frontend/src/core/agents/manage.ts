/** The rows of the agent management page, and changes to several agents. */

import { fetchAgentTeams, updateAgentTeam } from "@/core/work-board/api";
import type { RosterAgent } from "@/core/work-board/types";

import { foldText } from "./naming";
import type { CatalogAgent } from "./types";

/** Values of the filters that are no team, model or state. */
export const FILTER_ANY = "__any__";
export const FILTER_NONE = "__none__";

export type AgentAttention = "no_description" | "model_missing" | "failing";
export type AgentStateFilter = typeof FILTER_ANY | "working" | "attention";
export type AgentSort = "last_activity" | "name" | "runs";

export interface AgentRow {
  agent: CatalogAgent;
  /** What the work board knows; null for built-in agents and without a board. */
  roster: RosterAgent | null;
  attention: AgentAttention[];
  pinned: boolean;
}

export interface AgentRowFilter {
  query: string;
  team: string;
  model: string;
  state: AgentStateFilter;
}

/**
 * Why an agent needs a look. `models` is null while the model list is not
 * known, because a list that failed to load does not show that a model is gone.
 */
export function attentionOf(
  agent: CatalogAgent,
  roster: RosterAgent | null,
  models: ReadonlySet<string> | null,
): AgentAttention[] {
  if (!agent.product.management.can_edit) return [];
  const reasons: AgentAttention[] = [];
  if (!agent.description.trim()) reasons.push("no_description");
  if (agent.model && models && !models.has(agent.model))
    reasons.push("model_missing");
  if (roster?.failing) reasons.push("failing");
  return reasons;
}

export function buildAgentRows(
  agents: readonly CatalogAgent[],
  {
    roster,
    models,
    pinnedIds,
  }: {
    roster: readonly RosterAgent[];
    models: ReadonlySet<string> | null;
    pinnedIds: readonly string[];
  },
): AgentRow[] {
  const byName = new Map(roster.map((entry) => [entry.name, entry]));
  const pinned = new Set(pinnedIds);
  return agents.map((agent) => {
    const entry = byName.get(agent.name) ?? null;
    return {
      agent,
      roster: entry,
      attention: attentionOf(agent, entry, models),
      pinned: pinned.has(agent.product.id),
    };
  });
}

function matchesTeam(row: AgentRow, team: string): boolean {
  if (team === FILTER_ANY) return true;
  const teams = row.roster?.teams ?? [];
  // A built-in agent is never a member, so it is not one that still needs a team.
  if (team === FILTER_NONE)
    return row.agent.product.management.can_edit && teams.length === 0;
  return teams.some((entry) => entry.team_id === team);
}

export function filterAgentRows(
  rows: readonly AgentRow[],
  filter: AgentRowFilter,
): AgentRow[] {
  const words = foldText(filter.query).split(/\s+/).filter(Boolean);
  return rows.filter((row) => {
    const { agent } = row;
    const text = foldText(
      [
        agent.product.display_name,
        agent.name,
        agent.description,
        agent.model ?? "",
        ...(agent.skills ?? []),
        ...(agent.tool_groups ?? []),
      ].join(" "),
    );
    return (
      words.every((word) => text.includes(word)) &&
      matchesTeam(row, filter.team) &&
      (filter.model === FILTER_ANY ||
        (agent.model ?? FILTER_NONE) === filter.model) &&
      (filter.state === FILTER_ANY ||
        (filter.state === "attention"
          ? row.attention.length > 0
          : row.roster?.state === "working"))
    );
  });
}

/** Pinned agents first; then by the chosen order, and by name where that ties. */
export function sortAgentRows(
  rows: readonly AgentRow[],
  sort: AgentSort,
): AgentRow[] {
  const lastRun = (row: AgentRow) =>
    Date.parse(row.roster?.last_run_at ?? "") || 0;
  return [...rows].sort((a, b) => {
    const order =
      Number(b.pinned) - Number(a.pinned) ||
      (sort === "runs"
        ? (b.roster?.runs ?? 0) - (a.roster?.runs ?? 0)
        : sort === "last_activity"
          ? lastRun(b) - lastRun(a)
          : 0);
    return (
      order ||
      a.agent.product.display_name.localeCompare(
        b.agent.product.display_name,
        undefined,
        { numeric: true },
      )
    );
  });
}

export interface BulkResult<T> {
  done: T[];
  failed: { item: T; error: unknown }[];
}

/** One after the other, so a refusal of one never stops the rest. */
export async function changeEach<T>(
  items: readonly T[],
  change: (item: T) => Promise<unknown>,
): Promise<BulkResult<T>> {
  const result: BulkResult<T> = { done: [], failed: [] };
  for (const item of items) {
    try {
      await change(item);
      result.done.push(item);
    } catch (error) {
      result.failed.push({ item, error });
    }
  }
  return result;
}

/** Add agents to a team as it is now; those who are members stay as they are. */
export async function addAgentsToTeam(
  teamId: string,
  agents: readonly string[],
  role: string,
): Promise<void> {
  const team = (await fetchAgentTeams()).find((entry) => entry.id === teamId);
  if (!team) throw new Error("The team no longer exists");
  const present = new Set(team.members.map((member) => member.agent));
  const added = agents.filter((agent) => !present.has(agent));
  if (added.length === 0) return;
  await updateAgentTeam(teamId, {
    members: [
      ...team.members,
      ...added.map((agent) => ({ agent, role: role.trim() })),
    ],
  });
}
