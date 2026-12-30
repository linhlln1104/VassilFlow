import { afterEach, beforeEach, describe, expect, it, rs } from "@rstest/core";
import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { toast } from "sonner";

import { AgentForm } from "@/components/workspace/agents/agent-form";
import type { Agent, AgentDraft } from "@/core/agents/types";
import { enUS } from "@/core/i18n/locales/en-US";
import type { AgentTeam } from "@/core/work-board/types";

const api = rs.hoisted(() => ({
  createAgent: rs.fn(),
  draftAgent: rs.fn(),
  importAgentPackage: rs.fn(),
  updateAgent: rs.fn(),
  fetchAgentTeams: rs.fn(),
  updateAgentTeam: rs.fn(),
}));
const { push, state } = rs.hoisted(() => ({
  push: rs.fn(),
  state: { teams: [] as unknown[] },
}));
rs.mock("next/navigation", () => ({ useRouter: () => ({ push }) }));
rs.mock("@/core/agents/api", () => api);
rs.mock("@/core/work-board/api", () => ({
  fetchAgentTeams: api.fetchAgentTeams,
  updateAgentTeam: api.updateAgentTeam,
}));
rs.mock("@/core/agents/hooks", () => ({
  useAgents: () => ({
    agents: [{ name: "coder", display_name: "Coder" }],
    isLoading: false,
  }),
  useRefreshAgents: () => rs.fn(),
  useAgentToolGroups: () => ({ toolGroups: [], isLoading: false, error: null }),
}));
rs.mock("@/core/features/hooks", () => ({
  useWorkBoardFeature: () => ({ enabled: true, isLoading: false }),
}));
rs.mock("@/core/work-board/hooks", () => ({
  useAgentTeams: () => ({ data: state.teams }),
}));
rs.mock("@/core/features", () => ({
  useKnowledgeBaseEnabled: () => ({ scopeSelectionEnabled: false }),
}));
rs.mock("@/core/models/hooks", () => ({ useModels: () => ({ models: [] }) }));
rs.mock("@/core/subagents", () => ({
  useSubagents: () => ({ subagents: [] }),
}));
rs.mock("@/core/capabilities/hooks", () => ({
  useCapabilityInstallations: () => ({
    data: { items: [], can_manage: false },
    isLoading: false,
    isError: false,
  }),
}));
rs.mock("@/core/i18n/hooks", () => ({ useI18n: () => ({ t: enUS }) }));
rs.mock("sonner", () => ({ toast: { success: rs.fn(), error: rs.fn() } }));

const f = enUS.agents.form;
const blank: Agent = {
  name: "",
  description: "",
  model: null,
  tool_groups: null,
  skills: null,
};
const team = {
  id: "t1",
  name: "Web",
  lead_agent: "lead",
  reviewer_agent: null,
  members: [{ agent: "coder", role: "API" }],
} as unknown as AgentTeam;

const valueOf = (label: string) =>
  screen.getByLabelText<HTMLInputElement>(label).value;
const type = (label: string, value: string) =>
  fireEvent.change(screen.getByLabelText(label), { target: { value } });

beforeEach(() => {
  state.teams = [];
  for (const call of Object.values(api)) call.mockReset().mockResolvedValue({});
});
afterEach(() => {
  cleanup();
  push.mockClear();
  rs.mocked(toast.success).mockClear();
  rs.mocked(toast.error).mockClear();
});

describe("creating an agent", () => {
  it("makes the identifier from the name and opens the chat to try it", async () => {
    render(<AgentForm agent={blank} saved={false} />);
    type(enUS.agents.settingsDisplayName, "Kiểm thử web");
    type(f.instructions, "Test it.");
    fireEvent.click(screen.getByRole("button", { name: f.saveAndChat }));
    await waitFor(() =>
      expect(push).toHaveBeenCalledWith(
        "/workspace/agents/kiem-thu-web/chats/new",
      ),
    );
    expect(api.createAgent).toHaveBeenCalledWith(
      expect.objectContaining({
        name: "kiem-thu-web",
        display_name: "Kiểm thử web",
        soul: "Test it.",
      }),
    );
  });

  it("needs a name and refuses an identifier in use", () => {
    render(<AgentForm agent={blank} saved={false} />);
    fireEvent.click(screen.getByRole("button", { name: f.create }));
    expect(toast.error).toHaveBeenCalledWith(f.nameRequired);
    type(enUS.agents.settingsDisplayName, "Other");
    fireEvent.click(screen.getByRole("button", { name: f.identifierEdit }));
    type(f.identifier, "coder");
    fireEvent.click(screen.getByRole("button", { name: f.create }));
    expect(toast.error).toHaveBeenLastCalledWith(f.identifierTaken);
    expect(api.createAgent).not.toHaveBeenCalled();
  });

  it("fills the fields from a sentence without saving, and takes it back", async () => {
    api.draftAgent.mockResolvedValue({
      display_name: "Payments",
      description: "Pays",
      soul: "Handle payments.",
    });
    render(<AgentForm agent={blank} saved={false} />);
    type(enUS.agents.settingsDisplayName, "Mine");
    type(f.askLabel, "someone for payments");
    fireEvent.keyDown(screen.getByLabelText(f.askLabel), { key: "Enter" });
    await waitFor(() =>
      expect(valueOf(enUS.agents.settingsDisplayName)).toBe("Payments"),
    );
    expect(api.draftAgent).toHaveBeenCalledWith("someone for payments", null);
    expect(valueOf(f.instructions)).toBe("Handle payments.");
    expect(api.createAgent).not.toHaveBeenCalled();

    const [, options] = rs.mocked(toast.success).mock.calls[0]! as unknown as [
      string,
      { action: { onClick: () => void } },
    ];
    act(() => options.action.onClick());
    expect(valueOf(enUS.agents.settingsDisplayName)).toBe("Mine");
  });

  it("drops a draft that arrives after the form closed", async () => {
    let answer!: (draft: AgentDraft) => void;
    api.draftAgent.mockReturnValue(
      new Promise<AgentDraft>((resolve) => (answer = resolve)),
    );
    const { unmount } = render(<AgentForm agent={blank} saved={false} />);
    type(f.askLabel, "someone");
    fireEvent.click(screen.getByRole("button", { name: f.fill }));
    unmount();
    await act(async () =>
      answer({ display_name: "Late", description: "", soul: "" }),
    );
    expect(toast.success).not.toHaveBeenCalled();
  });

  it("fills a role template without a model", () => {
    render(<AgentForm agent={blank} saved={false} />);
    const template = enUS.agents.templates.tester;
    fireEvent.click(screen.getByRole("button", { name: template.name }));
    expect(valueOf(f.instructions)).toBe(template.instructions);
    expect(api.draftAgent).not.toHaveBeenCalled();
  });

  it("keeps a copy in the team of its original when the teams load late", async () => {
    const copy = { ...blank, display_name: "Coder 1" };
    const { rerender } = render(
      <AgentForm agent={copy} saved={false} copyOf="coder" />,
    );
    state.teams = [team];
    rerender(<AgentForm agent={{ ...copy }} saved={false} copyOf="coder" />);
    await waitFor(() =>
      expect(screen.getByLabelText(f.team).textContent).toContain("Web"),
    );
    expect(valueOf(f.teamRole)).toBe("API");
    api.fetchAgentTeams.mockResolvedValue([team]);
    fireEvent.click(screen.getByRole("button", { name: f.create }));
    await waitFor(() =>
      expect(api.updateAgentTeam).toHaveBeenCalledWith("t1", {
        members: [
          { agent: "coder", role: "API" },
          { agent: "coder-1", role: "API" },
        ],
      }),
    );
  });

  it("keeps a copy without memory without memory", async () => {
    render(
      <AgentForm
        agent={{ ...blank, display_name: "Coder 1" }}
        saved={false}
        memoryEnabled={false}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: f.create }));
    await waitFor(() => expect(api.importAgentPackage).toHaveBeenCalled());
    expect(api.importAgentPackage.mock.calls[0]![0]).toMatchObject({
      agent: { name: "coder-1", memory_enabled: false },
    });
    expect(api.createAgent).not.toHaveBeenCalled();
  });
});

describe("editing an agent", () => {
  it("sends only the words that changed", async () => {
    render(
      <AgentForm
        agent={{ ...blank, name: "coder", description: "Old", soul: "Keep" }}
        saved
      />,
    );
    type(f.description, "New");
    fireEvent.click(screen.getByRole("button", { name: enUS.common.save }));
    await waitFor(() => expect(push).toHaveBeenCalled());
    const [name, request] = api.updateAgent.mock.calls[0]!;
    expect(name).toBe("coder");
    expect(request).toMatchObject({ description: "New" });
    expect(request).not.toHaveProperty("soul");
    expect(request).not.toHaveProperty("display_name");
  });
});
