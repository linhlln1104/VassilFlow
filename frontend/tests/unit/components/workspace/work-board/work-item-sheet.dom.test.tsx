import { afterEach, expect, rs, test } from "@rstest/core";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";

const mocks = rs.hoisted(() => ({
  item: null as unknown,
  update: rs.fn(),
  remove: rs.fn(),
}));
rs.mock("@/core/work-board/hooks", () => {
  const idle = () => ({ mutate: rs.fn(), isPending: false });
  return {
    useWorkItem: () => ({ data: mocks.item, isError: false }),
    useStartWorkItem: idle,
    useStopWorkItem: idle,
    useAcceptWorkItem: idle,
    useRedoWorkItem: idle,
    useDeclineWorkItem: idle,
    useUpdateWorkItem: () => ({ mutate: mocks.update, isPending: false }),
    useDeleteWorkItem: () => ({ mutate: mocks.remove, isPending: false }),
  };
});

import { WorkItemSheet } from "@/components/workspace/work-board/work-item-sheet";
import { I18nProvider } from "@/core/i18n/context";
import { enUS } from "@/core/i18n/locales/en-US";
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
  acceptance: true,
  model_name: null,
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
          hasCustomAgents: false,
          teams: [],
          models: [{ name: "small", display_name: "Small" }],
          projects: [],
          agentNames: new Map([["checker", "Checker"]]),
          teamNames: new Map(),
          projectNames: new Map(),
          modelNames: new Map([["small", "Small"]]),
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

test("opens the numbered attempts of a subtask with their reviews and sessions", () => {
  mocks.item = {
    ...base,
    status: "in_progress",
    waiting_on: null,
    blocked_reason: null,
    phase: "subtask VF-2",
    subtasks: [
      {
        ...base,
        id: "a",
        key: "VF-2",
        parent_id: "p",
        status: "in_progress",
        waiting_on: null,
        blocked_reason: null,
        phase: "working",
        home_thread_id: "work-thread",
        history: [
          { at, kind: "work", status: "success", thread_id: "work-thread" },
          {
            at,
            kind: "review",
            agent: "checker",
            decision: "CHANGES",
            notes: "The header is missing.",
            thread_id: "review-thread",
          },
        ],
      },
    ],
  } satisfies WorkItemDetail;
  renderSheet();
  // Closed, the row says how far the newest attempt is.
  expect(screen.queryByText("The header is missing.")).toBeNull();
  const toggle = screen.getByRole("button", { name: /VF-2/ });
  expect(toggle.getAttribute("aria-expanded")).toBe("false");
  expect(toggle.textContent).toContain("2");
  fireEvent.click(toggle);
  expect(toggle.getAttribute("aria-expanded")).toBe("true");
  expect(screen.getByText(/Checker/)).toBeTruthy();
  expect(screen.getByText(/The header is missing/)).toBeTruthy();
  const copy = enUS.workBoard.attempts;
  expect(
    screen
      .getAllByRole("link", { name: copy.openSession })
      .map((link) => link.getAttribute("href")),
  ).toContain("/workspace/chats/work-thread");
  expect(
    screen.getByRole("link", { name: copy.openReview }).getAttribute("href"),
  ).toBe("/workspace/chats/review-thread");
});

test("changes whether the result waits, and leaves that to the item of a subtask", () => {
  mocks.item = {
    ...base,
    status: "todo",
    waiting_on: null,
    blocked_reason: null,
    subtasks: [],
  } satisfies WorkItemDetail;
  renderSheet();
  fireEvent.click(
    screen.getByRole("switch", { name: enUS.workBoard.sheet.acceptance }),
  );
  expect(mocks.update.mock.calls[0]?.[0]).toEqual({
    itemId: "p",
    payload: { acceptance: false },
  });
  cleanup();

  mocks.item = {
    ...base,
    parent_id: "parent",
    waiting_on: "user",
    subtasks: [],
  } satisfies WorkItemDetail;
  renderSheet();
  expect(screen.queryByRole("switch")).toBeNull();
  expect(screen.queryByTestId("work-item-actions")).toBeNull();
  expect(
    screen
      .getByRole("link", { name: enUS.workBoard.sheet.openParent })
      .getAttribute("href"),
  ).toBe("/workspace/work?item=parent");
});

test("tells an open objection from a failed delivery", () => {
  const ready = {
    ...base,
    home_thread_id: "session-1",
    waiting_on: "acceptance",
    subtasks: [],
    // The reason repeats the objection in the server's words.
    blocked_reason:
      "checker still asks for changes:\nThe total is still wrong.",
  };
  mocks.item = {
    ...ready,
    history: [
      {
        at,
        kind: "ready",
        objection: "The total is still wrong.",
        changed: ["outputs/new.md", "outputs/old.md"],
        deleted: ["outputs/old.md"],
      },
    ],
  } satisfies WorkItemDetail;
  renderSheet();
  expect(screen.getByText(enUS.workBoard.result.objection)).toBeTruthy();
  expect(screen.getAllByText(/The total is still wrong\./)).toHaveLength(1);
  // A deleted file has nothing to open.
  expect(screen.getByRole("link", { name: "outputs/new.md" })).toBeTruthy();
  expect(screen.queryByRole("link", { name: "outputs/old.md" })).toBeNull();
  expect(screen.getByText("outputs/old.md")).toBeTruthy();
  cleanup();

  mocks.item = {
    ...base,
    status: "done",
    waiting_on: null,
    subtasks: [],
    history: [
      { at, kind: "accepted", files: [], delivered: true, by_itself: true },
    ],
  } satisfies WorkItemDetail;
  renderSheet();
  expect(
    screen.getByText(enUS.workBoard.history.acceptedByItself),
  ).toBeTruthy();
  cleanup();

  mocks.item = {
    ...ready,
    blocked_reason: "The chat is busy.",
    history: [{ at, kind: "ready", changed: [] }],
  } satisfies WorkItemDetail;
  renderSheet();
  expect(screen.queryByText(enUS.workBoard.result.objection)).toBeNull();
  expect(screen.getByText("The chat is busy.")).toBeTruthy();
});

test("asks before deleting and says that the sessions go too", () => {
  mocks.item = { ...base, subtasks: [] } satisfies WorkItemDetail;
  renderSheet();
  const copy = enUS.workBoard.sheet;
  fireEvent.click(screen.getByRole("button", { name: copy.delete }));
  expect(mocks.remove).not.toHaveBeenCalled();
  expect(screen.getByRole("dialog", { name: /./ }).textContent).toMatch(
    /session/i,
  );
});
