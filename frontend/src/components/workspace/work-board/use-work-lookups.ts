"use client";

import { useMemo } from "react";

import { useI18n } from "@/core/i18n/hooks";
import type { Translations } from "@/core/i18n/locales/types";
import { useModels } from "@/core/models/hooks";
import type { Model } from "@/core/models/types";
import { useProjects } from "@/core/projects/hooks";
import { DEFAULT_AGENT } from "@/core/work-board/board";
import { useAgentRoster, useAgentTeams } from "@/core/work-board/hooks";
import type { AgentTeam, RosterAgent } from "@/core/work-board/types";

export type AgentOption = Pick<RosterAgent, "name" | "display_name"> &
  Partial<Pick<RosterAgent, "model">>;

export interface WorkLookups {
  /** The built-in default agent first, then the custom agents. */
  agents: AgentOption[];
  hasCustomAgents: boolean;
  teams: AgentTeam[];
  models: readonly Pick<
    Model,
    "name" | "display_name" | "locality" | "provider"
  >[];
  agentNames: ReadonlyMap<string, string>;
  teamNames: ReadonlyMap<string, string>;
  projectNames: ReadonlyMap<string, string>;
  modelNames: ReadonlyMap<string, string>;
  projects: { id: string; name: string }[];
  /** The agents, teams or models are on their way; false once a list failed. */
  loading?: boolean;
}

/**
 * Everybody the board accepts as assignee, reviewer or team member. The
 * default agent always exists, but the roster lists custom agents only.
 */
export function agentOptions(
  roster: readonly RosterAgent[],
  t: Translations,
): AgentOption[] {
  return [
    { name: DEFAULT_AGENT, display_name: t.workBoard.defaultAgent },
    ...roster.filter((agent) => agent.name !== DEFAULT_AGENT),
  ];
}

export function agentNameMap(
  agents: readonly AgentOption[],
): ReadonlyMap<string, string> {
  return new Map(
    agents.map((agent) => [agent.name, agent.display_name || agent.name]),
  );
}

/**
 * Names for the ids a work item carries. `namesOnly` is for the chat, which
 * shows no projects and does not follow the roster's activity.
 */
export function useWorkLookups({
  enabled = true,
  namesOnly = false,
}: { enabled?: boolean; namesOnly?: boolean } = {}): WorkLookups {
  const { t } = useI18n();
  const roster = useAgentRoster({ enabled, live: !namesOnly });
  const teams = useAgentTeams({ enabled });
  const projects = useProjects("active", { enabled: enabled && !namesOnly });
  const { models, isLoading: modelsLoading } = useModels({ enabled });
  const loading = roster.isLoading || teams.isLoading || modelsLoading;
  return useMemo(() => {
    const agentList = agentOptions(roster.data?.agents ?? [], t);
    const teamList = teams.data ?? [];
    const projectList = (projects.data ?? []).map((project) => ({
      id: project.id,
      name: project.name,
    }));
    return {
      agents: agentList,
      hasCustomAgents: agentList.length > 1,
      teams: teamList,
      models,
      agentNames: agentNameMap(agentList),
      teamNames: new Map(teamList.map((team) => [team.id, team.name])),
      projectNames: new Map(projectList.map((p) => [p.id, p.name])),
      modelNames: new Map(
        models.map((model) => [model.name, model.display_name || model.name]),
      ),
      projects: projectList,
      loading,
    };
  }, [loading, models, projects.data, roster.data, t, teams.data]);
}
