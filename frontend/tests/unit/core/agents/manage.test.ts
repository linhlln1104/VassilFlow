import { beforeEach, describe, expect, rs, test } from "@rstest/core";

const { fetchAgentTeams, updateAgentTeam } = rs.hoisted(() => ({
  fetchAgentTeams: rs.fn(),
  updateAgentTeam: rs.fn(),
}));
rs.mock("@/core/work-board/api", () => ({ fetchAgentTeams, updateAgentTeam }));

import { productOf } from "@/core/agents/catalog";
import {
  addAgentsToTeam,
  type AgentRowFilter,
  buildAgentRows,
  changeEach,
  FILTER_ANY,
  FILTER_NONE,
  filterAgentRows,
  sortAgentRows,
} from "@/core/agents/manage";
import {
  freeIdentifier,
  identifierOf,
  namesOfCopies,
} from "@/core/agents/naming";
import type { Agent, CatalogAgent } from "@/core/agents/types";
import type { RosterAgent } from "@/core/work-board/types";

function agent(
  name: string,
  fields: Partial<Agent> & { builtin?: boolean } = {},
): CatalogAgent {
  const { builtin, ...rest } = fields;
  const base: Agent = {
    name,
    description: `Does ${name}`,
    model: null,
    tool_groups: null,
    skills: null,
    ...rest,
  };
  const product = productOf(base);
  return {
    ...base,
    product: builtin
      ? {
          ...product,
          origin: "builtin",
          management: { can_edit: false, can_delete: false },
        }
      : product,
  };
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

const EVERY: AgentRowFilter = {
  query: "",
  team: FILTER_ANY,
  model: FILTER_ANY,
  state: FILTER_ANY,
};

describe("agent names", () => {
  test("makes an identifier from a Vietnamese name", () => {
    expect(identifierOf("Lập trình giao diện")).toBe("lap-trinh-giao-dien");
    expect(identifierOf("  Đội trưởng — số 2 ")).toBe("doi-truong-so-2");
    expect(identifierOf("审查员")).toBe("agent");
    expect(identifierOf("a".repeat(47) + " bc").length).toBeLessThanOrEqual(48);
    expect(identifierOf("a".repeat(47) + " bc")).toMatch(
      /^[a-z0-9-]*[a-z0-9]$/,
    );
  });

  test("numbers an identifier that is in use", () => {
    const taken = [{ name: "tester" }, { name: "Tester-2" }];
    expect(freeIdentifier("writer", taken)).toBe("writer");
    expect(freeIdentifier("tester", taken)).toBe("tester-3");
  });

  test("goes on with the first free numbers for copies", () => {
    expect(namesOfCopies("Lập trình", 2, [])).toEqual([
      { name: "lap-trinh-1", displayName: "Lập trình 1" },
      { name: "lap-trinh-2", displayName: "Lập trình 2" },
    ]);
    // 1 is in use as an identifier, 2 only as a name, 3 as both.
    const taken = [
      { name: "lap-trinh-1", display_name: "Old" },
      { name: "somebody", display_name: "lập trình 2" },
      { name: "lap-trinh-3", display_name: "Lập trình 3" },
    ];
    expect(
      namesOfCopies("Lập trình 3", 2, taken).map((one) => one.displayName),
    ).toEqual(["Lập trình 4", "Lập trình 5"]);
  });
});

describe("agent rows", () => {
  const agents = [
    agent("coder", { display_name: "Lập trình", model: "small" }),
    agent("tester", { description: " ", model: "gone" }),
    agent("writer", { skills: ["weekly-report"] }),
    agent("sample", { builtin: true, description: "", model: "gone" }),
  ];
  const roster = [
    entry("coder", {
      state: "working",
      teams: [{ team_id: "t1", team: "Web", role: "UI" }],
      runs: 3,
      last_run_at: "2026-12-01T00:00:00Z",
    }),
    entry("tester", { runs: 9, failing: true }),
    entry("writer", { last_run_at: "2026-12-02T00:00:00Z" }),
  ];
  const rows = buildAgentRows(agents, {
    roster,
    models: new Set(["small"]),
    pinnedIds: ["personal:tester"],
  });
  const names = (filter: Partial<AgentRowFilter>) =>
    filterAgentRows(rows, { ...EVERY, ...filter }).map((row) => row.agent.name);

  test("marks what needs a look, and leaves built-in agents alone", () => {
    expect(rows.map((row) => row.attention)).toEqual([
      [],
      ["no_description", "model_missing", "failing"],
      [],
      [],
    ]);
    // A model list that did not load says nothing about a model.
    const unknown = buildAgentRows(agents, {
      roster: [],
      models: null,
      pinnedIds: [],
    });
    expect(unknown[1]!.attention).toEqual(["no_description"]);
  });

  test("filters by words, team, model and state", () => {
    expect(names({ query: "lap trinh" })).toEqual(["coder"]);
    expect(names({ query: "WRITER does" })).toEqual(["writer"]);
    expect(names({ query: "report" })).toEqual(["writer"]);
    expect(names({ team: "t1" })).toEqual(["coder"]);
    expect(names({ team: FILTER_NONE })).toEqual(["tester", "writer"]);
    expect(names({ model: "gone" })).toEqual(["tester", "sample"]);
    expect(names({ model: FILTER_NONE })).toEqual(["writer"]);
    expect(names({ state: "working" })).toEqual(["coder"]);
    expect(names({ state: "attention" })).toEqual(["tester"]);
  });

  test("keeps pinned agents first in every order", () => {
    const order = (sort: Parameters<typeof sortAgentRows>[1]) =>
      sortAgentRows(rows, sort).map((row) => row.agent.name);
    expect(order("last_activity")).toEqual([
      "tester",
      "writer",
      "coder",
      "sample",
    ]);
    expect(order("runs")).toEqual(["tester", "coder", "sample", "writer"]);
    expect(order("name")).toEqual(["tester", "coder", "sample", "writer"]);
  });
});

describe("changes to several agents", () => {
  beforeEach(() => {
    fetchAgentTeams.mockReset();
    updateAgentTeam.mockReset();
  });

  test("goes on after a refusal and names it", async () => {
    const refusal = new Error("in use");
    const result = await changeEach(["a", "b", "c"], async (name) => {
      if (name === "b") throw refusal;
    });
    expect(result).toEqual({
      done: ["a", "c"],
      failed: [{ item: "b", error: refusal }],
    });
  });

  test("adds only new members and keeps the others as the server has them", async () => {
    const members = [{ agent: "a", role: "API" }];
    fetchAgentTeams.mockResolvedValue([{ id: "t1", members }]);
    await addAgentsToTeam("t1", ["a", "b"], " UI ");
    expect(updateAgentTeam).toHaveBeenCalledWith("t1", {
      members: [...members, { agent: "b", role: "UI" }],
    });
    updateAgentTeam.mockClear();
    await addAgentsToTeam("t1", ["a"], "Other");
    expect(updateAgentTeam).not.toHaveBeenCalled();
    await expect(addAgentsToTeam("gone", ["b"], "")).rejects.toThrow();
  });
});
