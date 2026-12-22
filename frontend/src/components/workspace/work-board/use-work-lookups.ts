"use client";

import { useMemo } from "react";

import { useProjects } from "@/core/projects/hooks";
import { useAgentRoster, useAgentTeams } from "@/core/work-board/hooks";
import type { AgentTeam, RosterAgent } from "@/core/work-board/types";

export interface WorkLookups {
  agents: RosterAgent[];
  teams: AgentTeam[];
  agentNames: ReadonlyMap<string, string>;
  teamNames: ReadonlyMap<string, string>;
  projectNames: ReadonlyMap<string, string>;
  projects: { id: string; name: string }[];
}

/**
 * Names for the ids a work item carries. Agents come from the roster, which
 * lists exactly the custom agents the board accepts as assignees.
 */
export function useWorkLookups(): WorkLookups {
  const roster = useAgentRoster();
  const teams = useAgentTeams();
  const projects = useProjects("active");
  return useMemo(() => {
    const agentList = roster.data?.agents ?? [];
    const teamList = teams.data ?? [];
    const projectList = (projects.data ?? []).map((project) => ({
      id: project.id,
      name: project.name,
    }));
    return {
      agents: agentList,
      teams: teamList,
      agentNames: new Map(
        agentList.map((agent) => [
          agent.name,
          agent.display_name || agent.name,
        ]),
      ),
      teamNames: new Map(teamList.map((team) => [team.id, team.name])),
      projectNames: new Map(projectList.map((p) => [p.id, p.name])),
      projects: projectList,
    };
  }, [projects.data, roster.data, teams.data]);
}
