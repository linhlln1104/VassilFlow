import { afterEach, beforeEach, expect, rs, test } from "@rstest/core";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import type { ReactNode } from "react";

const mocks = rs.hoisted(() => ({
  items: [] as unknown[],
  replace: rs.fn(),
  createWorkItem: rs.fn(),
  startWorkItem: rs.fn(),
}));
rs.mock("next/navigation", () => ({
  usePathname: () => "/workspace/work",
  useRouter: () => ({ replace: mocks.replace }),
  useSearchParams: () => new URLSearchParams(),
}));
rs.mock("@/core/work-board/api", () => ({
  fetchWorkItems: async () => ({ items: mocks.items, agents_working: 1 }),
  createWorkItem: mocks.createWorkItem,
  startWorkItem: mocks.startWorkItem,
}));
rs.mock("@/core/threads/hooks", () => ({
  useInfiniteThreads: () => ({
    data: {
      pages: [
        [
          {
            thread_id: "chat",
            values: { title: "ERP chat" },
            metadata: {},
          },
        ],
      ],
    },
  }),
}));
rs.mock("@/components/workspace/work-board/use-work-lookups", () => ({
  useWorkLookups: () => ({
    projects: [],
    agents: [{ name: "lead_agent", display_name: "Default agent" }],
    teams: [],
    models: [{ name: "luna", display_name: "Luna" }],
    agentNames: new Map([
      ["coder", "Coder"],
      ["checker", "Checker"],
    ]),
    teamNames: new Map(),
    projectNames: new Map(),
  }),
}));
rs.mock("@/components/workspace/work-board/work-page-frame", () => ({
  WorkPageFrame: ({ children }: { children: ReactNode }) => children,
}));
rs.mock("@/components/workspace/work-board/work-item-dialog", () => ({
  WorkItemDialog: () => null,
}));
rs.mock("@/components/workspace/work-board/work-item-sheet", () => ({
  WorkItemSheet: () => null,
}));

import { WorkBoardPage } from "@/components/workspace/work-board/work-board-page";
import { I18nProvider } from "@/core/i18n/context";
import { enUS } from "@/core/i18n/locales/en-US";
import { updateLocalSettings } from "@/core/settings/store";
import type { WorkItem } from "@/core/work-board/types";

const at = "2026-12-23T08:00:00Z";
const parent: WorkItem = {
  id: "p",
  number: 1,
  key: "VF-1",
  title: "ERP",
  description: "",
  project_id: null,
  parent_id: null,
  status: "in_progress",
  priority: "medium",
  position: 1,
  assignee_kind: "agent",
  assignee: "coder",
  reviewer_agent: "checker",
  source_thread_id: null,
  home_thread_id: null,
  phase: "subtasks VF-3",
  waiting_on: null,
  blocked_reason: null,
  acceptance: true,
  model_name: null,
  history: [],
  running: true,
  created_at: at,
  updated_at: at,
};
const part = (number: number, more: Partial<WorkItem>): WorkItem => ({
  ...parent,
  id: `s${number}`,
  number,
  key: `VF-${number}`,
  title: `Part ${number}`,
  parent_id: "p",
  phase: null,
  running: false,
  depends_on: [],
  ...more,
});
const parts = [
  part(2, {
    status: "done",
    history: [
      { at, kind: "work", round: 1, status: "success" },
      { at, kind: "review", round: 1, agent: "checker", decision: "APPROVE" },
    ],
  }),
  part(3, { status: "in_progress", phase: "working", depends_on: ["s2"] }),
  part(4, { status: "todo", depends_on: ["s2", "s3"] }),
];

const column = (status: string) =>
  within(screen.getByTestId(`work-column-${status}`));
const show = async () => {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <I18nProvider initialLocale="en-US">
        <WorkBoardPage />
      </I18nProvider>
    </QueryClientProvider>,
  );
  await screen.findByTestId("work-board");
};

beforeEach(() => {
  mocks.items = [parent, ...parts];
});
afterEach(() => {
  cleanup();
  mocks.replace.mockReset();
  mocks.createWorkItem.mockReset();
  mocks.startWorkItem.mockReset();
  updateLocalSettings("workSubtasks", true);
  updateLocalSettings("workModel", undefined);
});

test("shows each subtask as a card in the column of its own state", async () => {
  await show();
  const done = within(column("done").getByTestId("work-item-card-VF-2"));
  expect(done.getByText(/part of VF-1/)).toBeTruthy();
  expect(done.getByText("Attempt 1: approved by Checker")).toBeTruthy();

  const running = within(
    column("in_progress").getByTestId("work-item-card-VF-3"),
  );
  expect(running.getByTestId("work-state").textContent).toBe("Working");
  expect(running.queryByText(/Attempt 1/)).toBeNull();
  expect(column("in_progress").getByTestId("work-item-card-VF-1")).toBeTruthy();

  // VF-2 is done, so only the running subtask still holds this one back.
  const next = column("todo").getByTestId("work-item-card-VF-4");
  expect(within(next).getByText("Waits for VF-3")).toBeTruthy();
  fireEvent.click(next);
  expect(mocks.replace).toHaveBeenCalledWith("/workspace/work?item=s4", {
    scroll: false,
  });
});

test("says that the subtasks of a proposal wait for the approval", async () => {
  mocks.items = [
    { ...parent, status: "blocked", waiting_on: "approval", phase: null },
    part(2, { status: "todo" }),
  ];
  await show();
  expect(
    column("todo").getByText("Starts after you approve VF-1"),
  ).toBeTruthy();
});

test("hides the subtasks on request and remembers it", async () => {
  await show();
  fireEvent.click(screen.getByRole("switch", { name: "Show subtasks" }));
  expect(screen.queryByTestId("work-item-card-VF-3")).toBeNull();
  expect(screen.getByTestId("work-item-card-VF-1")).toBeTruthy();
  cleanup();
  await show();
  expect(screen.queryByTestId("work-item-card-VF-3")).toBeNull();
});

test("opens the subtasks of a finished item next to it", async () => {
  mocks.items = [
    { ...parent, status: "done", phase: null, running: false },
    part(2, { status: "done" }),
    part(3, { status: "done" }),
    part(4, { status: "cancelled" }),
  ];
  await show();
  expect(screen.queryByTestId("work-item-card-VF-2")).toBeNull();
  const toggle = screen.getByRole("button", { name: "2 subtasks of VF-1" });
  fireEvent.click(toggle);
  expect(toggle.getAttribute("aria-expanded")).toBe("true");
  expect(column("done").getByTestId("work-item-card-VF-2")).toBeTruthy();
  expect(column("done").getByTestId("work-item-card-VF-3")).toBeTruthy();
  fireEvent.click(toggle);
  expect(screen.queryByTestId("work-item-card-VF-2")).toBeNull();
});

const quick = enUS.workBoard.quick;
const box = () => screen.getByLabelText<HTMLTextAreaElement>(quick.label);

test("turns one sentence into a running item", async () => {
  updateLocalSettings("workModel", "luna");
  mocks.createWorkItem.mockResolvedValue({ ...parent, id: "new" });
  mocks.startWorkItem.mockResolvedValue({ ...parent, id: "new" });
  await show();
  const assign = screen.getByRole<HTMLButtonElement>("button", {
    name: quick.assign,
  });
  expect(assign.disabled).toBe(true);
  fireEvent.change(box(), { target: { value: " Add an export " } });
  // Enter that ends a composed Vietnamese letter does not send.
  fireEvent.keyDown(box(), { key: "Enter", keyCode: 229 });
  fireEvent.keyDown(box(), { key: "Enter", shiftKey: true });
  expect(mocks.createWorkItem).not.toHaveBeenCalled();
  fireEvent.keyDown(box(), { key: "Enter" });
  await waitFor(() => expect(mocks.startWorkItem).toHaveBeenCalledWith("new"));
  expect(mocks.createWorkItem.mock.calls).toEqual([
    [
      {
        title: "Add an export",
        description: "",
        project_id: null,
        status: "todo",
        priority: "medium",
        assignee_kind: "agent",
        assignee: "lead_agent",
        reviewer_agent: "lead_agent",
        model_name: "luna",
        acceptance: true,
        source_thread_id: null,
      },
    ],
  ]);
  await waitFor(() => expect(box().value).toBe(""));
});

test("keeps the text when no item was made, and never makes a second one", async () => {
  mocks.createWorkItem.mockRejectedValueOnce(new Error("offline"));
  await show();
  fireEvent.change(box(), { target: { value: "Add an export" } });
  fireEvent.keyDown(box(), { key: "Enter" });
  await waitFor(() => expect(mocks.createWorkItem).toHaveBeenCalledTimes(1));
  expect(box().value).toBe("Add an export");

  mocks.createWorkItem.mockResolvedValue({ ...parent, id: "new" });
  mocks.startWorkItem.mockRejectedValue(new Error("needs a sandbox"));
  await waitFor(() =>
    expect(
      screen.getByRole<HTMLButtonElement>("button", { name: quick.assign })
        .disabled,
    ).toBe(false),
  );
  fireEvent.keyDown(box(), { key: "Enter" });
  await waitFor(() => expect(box().value).toBe(""));
  expect(mocks.startWorkItem).toHaveBeenCalledTimes(1);
});
