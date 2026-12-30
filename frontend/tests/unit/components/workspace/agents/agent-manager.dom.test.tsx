import { afterEach, beforeEach, describe, expect, it, rs } from "@rstest/core";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { toast } from "sonner";

import { AgentManager } from "@/components/workspace/agents/agent-manager";
import type * as AgentsApi from "@/core/agents/api";
import { AgentInUseError } from "@/core/agents/api";
import { productOf } from "@/core/agents/catalog";
import type { Agent, CatalogAgent } from "@/core/agents/types";
import { enUS } from "@/core/i18n/locales/en-US";
import type { AgentTeam, RosterAgent } from "@/core/work-board/types";

const api = rs.hoisted(() => ({
  deleteAgent: rs.fn(),
  updateAgent: rs.fn(),
}));
const { state, refetch } = rs.hoisted(() => ({
  refetch: rs.fn(),
  state: {
    agents: [] as unknown[],
    manage: true,
    board: true,
    rosterError: false,
    roster: [] as unknown[],
    teams: [] as unknown[],
  },
}));
rs.mock("next/navigation", () => ({
  useRouter: () => ({ push: rs.fn() }),
  usePathname: () => "/workspace/agents",
}));
rs.mock("@/core/agents/api", () => ({
  ...rs.requireActual<typeof AgentsApi>("@/core/agents/api"),
  ...api,
}));
rs.mock("@/core/agents/hooks", () => ({
  useAgents: () => ({
    agents: state.agents,
    customAgentManagementEnabled: state.manage,
    isLoading: false,
    error: null,
  }),
  useAgentPins: () => ({ pinnedIds: [], updatePinnedIds: rs.fn() }),
  useRefreshAgents: () => rs.fn(),
  useImportAgentPackage: () => ({ isPending: false, mutateAsync: rs.fn() }),
}));
rs.mock("@/core/auth/AuthProvider", () => ({
  useAuth: () => ({ user: { id: "u1" } }),
}));
rs.mock("@/core/features/hooks", () => ({
  useWorkBoardFeature: () => ({ enabled: state.board, isLoading: false }),
}));
rs.mock("@/core/work-board/hooks", () => ({
  useAgentRoster: () => ({
    data: { agents: state.roster },
    isError: state.rosterError,
    refetch,
  }),
  useAgentTeams: () => ({ data: state.teams }),
}));
rs.mock("@/core/models/hooks", () => ({
  useModels: () => ({ models: [{ name: "small", display_name: "Small" }] }),
}));
rs.mock("@/core/i18n/hooks", () => ({
  useI18n: () => ({ t: enUS, locale: "en-US" }),
}));
rs.mock("@/components/workspace/workspace-container", () => {
  const Pass = ({ children }: { children?: React.ReactNode }) => (
    <div>{children}</div>
  );
  return {
    WorkspaceBody: Pass,
    WorkspaceContainer: Pass,
    WorkspaceHeader: Pass,
  };
});
rs.mock("sonner", () => ({ toast: { success: rs.fn(), error: rs.fn() } }));

const m = enUS.agents.manage;

function agent(name: string, fields: Partial<Agent> = {}): CatalogAgent {
  const base: Agent = {
    name,
    display_name: name,
    description: `Does ${name}`,
    model: "small",
    tool_groups: null,
    skills: null,
    ...fields,
  };
  return { ...base, product: productOf(base) };
}

function entry(name: string, fields: Partial<RosterAgent> = {}): RosterAgent {
  return {
    name,
    display_name: name,
    description: "",
    model: null,
    state: "idle",
    current_items: [],
    teams: [],
    runs: 0,
    active: 0,
    failed: 0,
    last_run_at: null,
    total_tokens: 0,
    ...fields,
  };
}

const team = {
  id: "t1",
  name: "Web",
  lead_agent: "lead",
  reviewer_agent: null,
  members: [{ agent: "coder", role: "UI" }],
} as unknown as AgentTeam;

const select = (name: string) =>
  fireEvent.click(screen.getByRole("checkbox", { name: m.select(name) }));
const press = (name: string) =>
  fireEvent.click(
    within(screen.getByRole("toolbar")).getByRole("button", { name }),
  );

beforeEach(() => {
  api.deleteAgent.mockReset().mockResolvedValue(undefined);
  api.updateAgent.mockReset().mockResolvedValue({});
  const builtin = agent("sample");
  Object.assign(state, {
    agents: [
      agent("lead"),
      agent("coder"),
      agent("tester", { model: "gone" }),
      {
        ...builtin,
        product: {
          ...builtin.product,
          origin: "builtin",
          management: { can_edit: false, can_delete: false },
        },
      },
    ],
    manage: true,
    board: true,
    rosterError: false,
    roster: [
      entry("lead", {
        teams: [{ team_id: "t1", team: "Web", role: "lead" }],
        runs: 5,
        failed: 2,
      }),
      entry("coder", { teams: [{ team_id: "t1", team: "Web", role: "UI" }] }),
      entry("tester"),
    ],
    teams: [team],
  });
});
afterEach(() => {
  cleanup();
  rs.mocked(toast.success).mockClear();
  rs.mocked(toast.error).mockClear();
});

describe("the agents table", () => {
  it("shows team, model, runs and what needs a look", () => {
    render(<AgentManager />);
    const row = screen.getByRole("link", { name: "lead" }).closest("tr")!;
    expect(row.textContent).toContain("Web");
    expect(row.textContent).toContain("Small");
    expect(row.textContent).toContain(m.failedRuns(2));
    expect(screen.getByText(m.attentionReasons.model_missing)).toBeTruthy();
    expect(screen.getByText(m.count(4, 1))).toBeTruthy();
    // A built-in agent cannot be chosen for a change.
    expect(
      screen.queryByRole("checkbox", { name: m.select("sample") }),
    ).toBeNull();
  });

  it("leaves out what comes from the work board while it is off", () => {
    Object.assign(state, { board: false, roster: [], teams: [] });
    render(<AgentManager />);
    const heads = screen
      .getAllByRole("columnheader")
      .map((head) => head.textContent);
    expect(heads).toContain(m.columns.model);
    expect(heads).not.toContain(m.columns.teams);
    expect(heads).not.toContain(m.columns.runs);
    select("coder");
    expect(screen.queryByRole("button", { name: m.addToTeam })).toBeNull();
  });

  it("stays readable while custom agents are off on the server", () => {
    state.manage = false;
    render(<AgentManager />);
    expect(screen.getByRole("link", { name: "sample" })).toBeTruthy();
    expect(screen.queryByRole("checkbox")).toBeNull();
    expect(
      screen.queryByRole("button", { name: enUS.agents.importAgent }),
    ).toBeNull();
  });

  it("keeps the agents when the board data does not load", () => {
    Object.assign(state, { rosterError: true, roster: [] });
    render(<AgentManager />);
    expect(screen.getByText(m.rosterFailed)).toBeTruthy();
    expect(screen.getByRole("link", { name: "coder" })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: enUS.workBoard.retry }));
    expect(refetch).toHaveBeenCalled();
  });

  it("changes only the chosen agents that the filter still shows", async () => {
    render(<AgentManager />);
    fireEvent.click(screen.getByRole("checkbox", { name: m.selectAll }));
    expect(screen.getByText(m.selected(3))).toBeTruthy();
    fireEvent.change(screen.getByLabelText(enUS.agents.searchPlaceholder), {
      target: { value: "tester" },
    });
    expect(screen.getByText(m.selected(1))).toBeTruthy();
    press(m.changeModel);
    fireEvent.click(screen.getByRole("button", { name: m.apply }));
    await waitFor(() => expect(toast.success).toHaveBeenCalled());
    expect(api.updateAgent.mock.calls).toEqual([["tester", { model: null }]]);
  });

  it("names each agent that a change to several did not reach", async () => {
    api.updateAgent.mockImplementation(async (name: string) => {
      if (name === "coder") throw new Error("Refused by the server");
    });
    render(<AgentManager />);
    select("coder");
    select("tester");
    press(m.changeModel);
    fireEvent.click(screen.getByRole("button", { name: m.apply }));
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain(m.failedTitle(1));
    expect(alert.textContent).toContain("coder");
    expect(alert.textContent).toContain("Refused by the server");
    expect(toast.success).toHaveBeenCalledWith(m.changed(1));
    // Trying again leaves out the one that is done.
    api.updateAgent.mockClear();
    fireEvent.click(screen.getByRole("button", { name: m.apply }));
    await waitFor(() => expect(api.updateAgent).toHaveBeenCalled());
    expect(api.updateAgent.mock.calls.map(([name]) => name)).toEqual(["coder"]);
  });

  it("deletes members and keeps the lead of a team", async () => {
    render(<AgentManager />);
    select("lead");
    select("coder");
    press(enUS.agents.delete);
    const dialog = screen.getByRole("dialog");
    expect(dialog.textContent).toContain(m.deleteBody);
    expect(dialog.textContent).toContain(m.deleteKept("lead", "Web"));
    expect(dialog.textContent).toContain(m.deleteLeavesTeams("coder", "Web"));
    expect(api.deleteAgent).not.toHaveBeenCalled();
    fireEvent.click(
      within(dialog).getByRole("button", { name: m.deleteAction(1) }),
    );
    await waitFor(() => expect(toast.success).toHaveBeenCalled());
    expect(api.deleteAgent.mock.calls).toEqual([["coder"]]);
  });

  it("says which work holds an agent that the server keeps", async () => {
    api.deleteAgent.mockRejectedValue(
      new AgentInUseError("in use", ["VF-7"], []),
    );
    render(<AgentManager />);
    select("tester");
    press(enUS.agents.delete);
    fireEvent.click(screen.getByRole("button", { name: m.deleteAction(1) }));
    expect((await screen.findByRole("alert")).textContent).toContain("VF-7");
    expect(toast.success).not.toHaveBeenCalled();
  });
});
