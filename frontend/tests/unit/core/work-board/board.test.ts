import { describe, expect, it } from "@rstest/core";

import {
  assigneeName,
  BOARD_COLUMNS,
  canDropOn,
  canStart,
  canStop,
  changedFiles,
  decodeAssignee,
  encodeAssignee,
  excerpt,
  formatTokens,
  groupItemsIntoColumns,
  historyNewestFirst,
  matchesRosterQuery,
  NONE_VALUE,
  positionAfter,
  sortInboxEntries,
  sortRoster,
  subtaskProgress,
  usageModels,
  WORK_BOARD_ACTIVE_POLL_MS,
  workItemsRefetchInterval,
} from "@/core/work-board/board";
import type { WorkItem } from "@/core/work-board/types";

function item(overrides: Partial<WorkItem> = {}): WorkItem {
  return {
    id: "a",
    number: 1,
    key: "VF-1",
    title: "Item",
    description: "",
    project_id: null,
    parent_id: null,
    status: "todo",
    priority: "medium",
    position: 1,
    assignee_kind: null,
    assignee: null,
    reviewer_agent: null,
    source_thread_id: null,
    home_thread_id: null,
    phase: null,
    waiting_on: null,
    blocked_reason: null,
    history: [],
    running: false,
    created_at: "2026-12-01T00:00:00Z",
    updated_at: "2026-12-01T00:00:00Z",
    ...overrides,
  };
}

describe("groupItemsIntoColumns", () => {
  it("puts top-level items in their status column and leaves subtasks off", () => {
    const columns = groupItemsIntoColumns([
      item({ id: "a", status: "backlog" }),
      item({ id: "b", status: "in_review" }),
      item({ id: "c", status: "cancelled" }),
      item({ id: "d", status: "done", parent_id: "b" }),
    ]);
    expect(columns.backlog.map((i) => i.id)).toEqual(["a"]);
    expect(columns.in_review.map((i) => i.id)).toEqual(["b"]);
    expect(columns.cancelled.map((i) => i.id)).toEqual(["c"]);
    expect(columns.done).toEqual([]);
  });

  it("orders cards by position, then by the newest update", () => {
    const columns = groupItemsIntoColumns([
      item({ id: "late", position: 2 }),
      item({ id: "old", position: 1, updated_at: "2026-12-01T00:00:00Z" }),
      item({ id: "new", position: 1, updated_at: "2026-12-02T00:00:00Z" }),
    ]);
    expect(columns.todo.map((i) => i.id)).toEqual(["new", "old", "late"]);
  });

  it("filters by assignee kind", () => {
    const items = [
      item({ id: "agent", assignee_kind: "agent", assignee: "coder" }),
      item({ id: "team", assignee_kind: "team", assignee: "t1" }),
      item({ id: "me", assignee_kind: "user", assignee: "u1" }),
      item({ id: "nobody" }),
    ];
    const ids = (filter: Parameters<typeof groupItemsIntoColumns>[1]) =>
      groupItemsIntoColumns(items, filter).todo.map((i) => i.id);
    expect(ids("all")).toHaveLength(4);
    expect(ids("agents")).toEqual(["agent"]);
    expect(ids("teams")).toEqual(["team"]);
    expect(ids("mine")).toEqual(["me"]);
  });

  it("shows the six board columns in order, cancelled apart", () => {
    expect(BOARD_COLUMNS).toEqual([
      "backlog",
      "todo",
      "in_progress",
      "in_review",
      "blocked",
      "done",
    ]);
  });
});

describe("subtaskProgress", () => {
  it("counts done subtasks of one parent", () => {
    const items = [
      item({ id: "p" }),
      item({ id: "s1", parent_id: "p", status: "done" }),
      item({ id: "s2", parent_id: "p", status: "in_progress" }),
      item({ id: "s3", parent_id: "other", status: "done" }),
    ];
    expect(subtaskProgress("p", items)).toEqual({ done: 1, total: 2 });
  });

  it("leaves out the subtasks a new plan replaced", () => {
    const items = [
      item({ id: "s1", parent_id: "p", status: "done" }),
      item({ id: "s2", parent_id: "p", status: "cancelled" }),
      item({ id: "s3", parent_id: "p", status: "todo" }),
      item({ id: "s4", parent_id: "q", status: "cancelled" }),
    ];
    expect(subtaskProgress("p", items)).toEqual({ done: 1, total: 2 });
    expect(subtaskProgress("q", items)).toBeNull();
  });

  it("is null for an item without subtasks", () => {
    expect(subtaskProgress("p", [item({ id: "p" })])).toBeNull();
  });
});

describe("usage", () => {
  it("names every model once and falls back for runs without one", () => {
    const usage = {
      runs: 3,
      total_tokens: 1500,
      models: [
        { model: "small", runs: 2, total_tokens: 1000 },
        { model: null, runs: 1, total_tokens: 500 },
      ],
    };
    expect(usageModels(usage, "Unknown")).toBe("small, Unknown");
    expect(
      usageModels({ runs: 0, total_tokens: 0, models: [] }, "Unknown"),
    ).toBeNull();
    expect(usageModels(undefined, "Unknown")).toBeNull();
    expect(formatTokens(52308, "en-US")).toBe("52K");
    expect(formatTokens(Number.NaN, "en-US")).toBe("0");
  });
});

describe("drag targets", () => {
  it("accepts only the manual columns", () => {
    const card = item({ status: "todo" });
    expect(canDropOn(card, "backlog")).toBe(true);
    expect(canDropOn(card, "done")).toBe(true);
    expect(canDropOn(card, "cancelled")).toBe(true);
    expect(canDropOn(card, "in_progress")).toBe(false);
    expect(canDropOn(card, "in_review")).toBe(false);
    expect(canDropOn(card, "blocked")).toBe(false);
  });

  it("refuses the card's own column, a running card and a subtask", () => {
    expect(canDropOn(item({ status: "todo" }), "todo")).toBe(false);
    expect(canDropOn(item({ running: true }), "done")).toBe(false);
    expect(canDropOn(item({ phase: "subtask VF-2" }), "done")).toBe(false);
    expect(canDropOn(item({ parent_id: "p" }), "done")).toBe(false);
  });

  it("lets a blocked card go back to To do", () => {
    expect(canDropOn(item({ status: "blocked" }), "todo")).toBe(true);
  });

  it("places a dropped card after the column's last card", () => {
    expect(positionAfter([])).toBe(1);
    expect(positionAfter([{ position: 3 }, { position: 7 }])).toBe(8);
  });
});

describe("start and stop", () => {
  const assigned = { assignee_kind: "agent" as const, assignee: "coder" };

  it("starts an idle top-level item with an agent or a team", () => {
    expect(canStart(item({ ...assigned, status: "todo" }))).toBe(true);
    expect(canStart(item({ ...assigned, status: "backlog" }))).toBe(true);
    expect(canStart(item({ ...assigned, status: "blocked" }))).toBe(true);
    expect(
      canStart(item({ assignee_kind: "team", assignee: "t1", status: "todo" })),
    ).toBe(true);
  });

  it("does not start without an assignee, for the user, or elsewhere", () => {
    expect(canStart(item({ status: "todo" }))).toBe(false);
    expect(
      canStart(item({ assignee_kind: "user", assignee: "u1", status: "todo" })),
    ).toBe(false);
    expect(canStart(item({ ...assigned, status: "done" }))).toBe(false);
    expect(canStart(item({ ...assigned, running: true }))).toBe(false);
    expect(canStart(item({ ...assigned, parent_id: "p" }))).toBe(false);
  });

  it("stops a running top-level item only", () => {
    expect(canStop(item({ running: true, phase: "working" }))).toBe(true);
    expect(canStop(item({ phase: "queued", running: null }))).toBe(true);
    expect(canStop(item())).toBe(false);
    expect(canStop(item({ parent_id: "p", phase: "working" }))).toBe(false);
  });
});

describe("polling", () => {
  it("polls while any item has a phase and stops otherwise", () => {
    expect(workItemsRefetchInterval(undefined)).toBe(false);
    expect(workItemsRefetchInterval([item()])).toBe(false);
    expect(
      workItemsRefetchInterval([item(), item({ phase: "reviewing" })]),
    ).toBe(WORK_BOARD_ACTIVE_POLL_MS);
  });
});

describe("assignee picker values", () => {
  it("round-trips agents and teams", () => {
    expect(decodeAssignee(encodeAssignee("agent", "coder"), "u1")).toEqual({
      kind: "agent",
      assignee: "coder",
    });
    expect(decodeAssignee(encodeAssignee("team", "t:1"), "u1")).toEqual({
      kind: "team",
      assignee: "t:1",
    });
  });

  it("fills in the user's id for me, and nobody for anything else", () => {
    expect(decodeAssignee(encodeAssignee("user", "u1"), "u2")).toEqual({
      kind: "user",
      assignee: "u2",
    });
    expect(encodeAssignee(null, null)).toBe(NONE_VALUE);
    expect(decodeAssignee(NONE_VALUE, "u1")).toEqual({
      kind: null,
      assignee: null,
    });
    expect(decodeAssignee("robot:x", "u1").kind).toBeNull();
  });

  it("names an assignee, falling back to the raw id", () => {
    const agents = new Map([["coder", "Coder"]]);
    const teams = new Map([["t1", "Web team"]]);
    expect(
      assigneeName(
        { assignee_kind: "agent", assignee: "coder" },
        agents,
        teams,
      ),
    ).toBe("Coder");
    expect(
      assigneeName({ assignee_kind: "team", assignee: "t1" }, agents, teams),
    ).toBe("Web team");
    expect(
      assigneeName({ assignee_kind: "agent", assignee: "gone" }, agents, teams),
    ).toBe("gone");
    expect(
      assigneeName({ assignee_kind: null, assignee: null }, agents, teams),
    ).toBeNull();
  });
});

describe("history helpers", () => {
  it("reads changed files defensively", () => {
    expect(changedFiles({ changed: ["a.py", 3, "b.py"] })).toEqual([
      "a.py",
      "b.py",
    ]);
    expect(changedFiles({ changed: "a.py" })).toEqual([]);
  });

  it("lists history newest first", () => {
    expect(
      historyNewestFirst([
        { at: "1", kind: "started" },
        { at: "2", kind: "work" },
      ]).map((entry) => entry.kind),
    ).toEqual(["work", "started"]);
    expect(historyNewestFirst(null)).toEqual([]);
  });

  it("shortens long text with an ellipsis", () => {
    expect(excerpt("  short  ")).toBe("short");
    expect(excerpt("abcdefghij", 5)).toBe("abcd…");
  });
});

describe("roster and inbox order", () => {
  const agents = [
    {
      name: "a",
      display_name: "Alpha",
      description: "",
      runs: 5,
      last_run_at: null,
    },
    {
      name: "b",
      display_name: "Beta",
      description: "writes docs",
      runs: 1,
      last_run_at: "2026-12-02T00:00:00Z",
    },
    {
      name: "c",
      display_name: "Gamma",
      description: "",
      runs: 9,
      last_run_at: "2026-12-01T00:00:00+00:00",
    },
  ];

  it("sorts by last activity with never-run agents last", () => {
    expect(sortRoster(agents, "last_activity").map((a) => a.name)).toEqual([
      "b",
      "c",
      "a",
    ]);
  });

  it("sorts by runs", () => {
    expect(sortRoster(agents, "runs").map((a) => a.name)).toEqual([
      "c",
      "a",
      "b",
    ]);
  });

  it("searches name, display name and description", () => {
    expect(agents.filter((a) => matchesRosterQuery(a, "DOCS"))).toHaveLength(1);
    expect(agents.filter((a) => matchesRosterQuery(a, "gam"))).toHaveLength(1);
    expect(agents.filter((a) => matchesRosterQuery(a, " "))).toHaveLength(3);
  });

  it("lists inbox entries newest first", () => {
    expect(
      sortInboxEntries([
        { id: "old", updated_at: "2026-12-01T00:00:00Z" },
        { id: "none", updated_at: null },
        { id: "new", updated_at: "2026-12-03T00:00:00Z" },
      ]).map((entry) => entry.id),
    ).toEqual(["new", "old", "none"]);
  });
});
