import { afterEach, expect, rs, test } from "@rstest/core";
import { cleanup, render, screen } from "@testing-library/react";

const mocks = rs.hoisted(() => ({ item: null as unknown }));
rs.mock("@/core/work-board/hooks", () => {
  const idle = () => ({ mutate: rs.fn(), isPending: false });
  return {
    useWorkItem: () => ({ data: mocks.item, isError: false }),
    useStartWorkItem: idle,
    useStopWorkItem: idle,
    useDeleteWorkItem: idle,
  };
});

import { WorkItemSheet } from "@/components/workspace/work-board/work-item-sheet";
import { I18nProvider } from "@/core/i18n/context";
import type { WorkItem, WorkItemDetail } from "@/core/work-board/types";

afterEach(cleanup);

const at = "2026-12-22T10:00:00Z";
const base: WorkItem = {
  id: "p",
  number: 1,
  key: "VF-1",
  title: "Web app",
  description: "",
  project_id: null,
  parent_id: null,
  status: "blocked",
  priority: "medium",
  position: 1,
  assignee_kind: "team",
  assignee: "team",
  reviewer_agent: null,
  source_thread_id: null,
  home_thread_id: null,
  phase: null,
  waiting_on: "user",
  blocked_reason: "Subtask VF-3 is blocked",
  history: [],
  running: false,
  created_at: at,
  updated_at: at,
};

function renderSheet() {
  render(
    <I18nProvider initialLocale="en-US">
      <WorkItemSheet
        itemId="p"
        onOpenChange={() => undefined}
        lookups={{
          agents: [],
          teams: [],
          projects: [],
          agentNames: new Map(),
          teamNames: new Map(),
          projectNames: new Map(),
        }}
      />
    </I18nProvider>,
  );
}

test("shows what parallel subtasks wait for, their conflicts and the combined review", () => {
  const child = { ...base, parent_id: "p", status: "todo" as const };
  mocks.item = {
    ...base,
    phase: "subtasks VF-2, VF-3",
    history: [
      {
        at,
        kind: "merge_conflict",
        files: ["app.py", "util.py"],
        notes: "Another subtask changed app.py first.",
      },
      {
        at,
        kind: "combined_review",
        agent: "checker",
        decision: "CHANGES",
        notes: "The two parts disagree.",
        refused_tools: ["bash", "web_search"],
      },
    ],
    subtasks: [
      { ...child, id: "a", key: "VF-2", status: "done", depends_on: [] },
      {
        ...child,
        id: "b",
        key: "VF-3",
        depends_on: ["a"],
        home_thread_id: "worker-thread",
      },
      { ...child, id: "c", key: "VF-4", depends_on: ["a", "b"] },
    ],
  } satisfies WorkItemDetail;
  renderSheet();
  expect(screen.getByText("Two subtasks changed the same file")).toBeTruthy();
  expect(screen.getByText("app.py, util.py")).toBeTruthy();
  expect(screen.getByText(/Another subtask changed app.py/)).toBeTruthy();
  expect(screen.getByText("Review of the combined result")).toBeTruthy();
  expect(screen.getByText("Changes requested")).toBeTruthy();
  expect(screen.getByText(/The two parts disagree/)).toBeTruthy();
  expect(
    screen.getByText(
      "Not run, because they need your approval: bash, web_search",
    ),
  ).toBeTruthy();
  // Only a subtask that has a thread links to it.
  expect(
    screen.getAllByRole("link").map((el) => el.getAttribute("href")),
  ).toEqual(["/workspace/chats/worker-thread"]);
  // A finished subtask holds nobody up.
  expect(screen.getAllByText(/^after /).map((el) => el.textContent)).toEqual([
    "after VF-3",
  ]);
});

test("shows the new plan, the lead's question and what each model used", () => {
  const detail: WorkItemDetail = {
    ...base,
    usage: {
      runs: 3,
      total_tokens: 52408,
      models: [
        { model: "small", runs: 1, total_tokens: 52308 },
        { model: null, runs: 2, total_tokens: 100 },
      ],
    },
    history: [
      {
        at,
        kind: "replanned",
        key: "VF-2",
        reason: "still asks for changes",
        run_id: "r1",
        subtasks: [{}, {}],
        model: "small",
        total_tokens: 52308,
      },
      { at, kind: "needs_user", key: "VF-3", question: "Which footer text?" },
    ],
    subtasks: [
      {
        ...base,
        id: "c",
        key: "VF-2",
        parent_id: "p",
        status: "cancelled",
        usage: {
          runs: 1,
          total_tokens: 1000,
          models: [{ model: "small", runs: 1, total_tokens: 1000 }],
        },
      },
    ],
  };
  mocks.item = detail;
  renderSheet();
  expect(screen.getByText("small: 52,308 tokens, 1 run")).toBeTruthy();
  expect(screen.getByText("Unknown model: 100 tokens, 2 runs")).toBeTruthy();
  expect(screen.getByText("Planned again after VF-2: 2 subtasks")).toBeTruthy();
  expect(screen.getByText("still asks for changes")).toBeTruthy();
  expect(screen.getByText("small · 52K tokens")).toBeTruthy();
  expect(screen.getByText("The lead asks you")).toBeTruthy();
  expect(screen.getByText("Which footer text?")).toBeTruthy();
  expect(screen.getByText("small · 1K tokens")).toBeTruthy();
});
