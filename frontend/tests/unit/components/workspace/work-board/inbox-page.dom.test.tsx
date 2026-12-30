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
  entries: [] as unknown[],
  items: [] as unknown[],
  search: "",
  replace: rs.fn(),
  hideInboxChat: rs.fn(),
  redoWorkItem: rs.fn(),
  declineWorkItem: rs.fn(),
  deleteWorkItem: rs.fn(),
  toast: { success: rs.fn(), error: rs.fn() },
}));
rs.mock("sonner", () => ({ toast: mocks.toast }));
rs.mock("next/navigation", () => ({
  usePathname: () => "/workspace/work/inbox",
  useRouter: () => ({ replace: mocks.replace }),
  useSearchParams: () => new URLSearchParams(mocks.search),
}));
rs.mock("@/core/work-board/api", () => ({
  fetchWorkInbox: async () => ({ entries: mocks.entries }),
  fetchWorkItems: async () => ({ items: mocks.items, agents_working: 0 }),
  hideInboxChat: mocks.hideInboxChat,
  redoWorkItem: mocks.redoWorkItem,
  declineWorkItem: mocks.declineWorkItem,
  deleteWorkItem: mocks.deleteWorkItem,
}));
rs.mock("@/components/workspace/work-board/use-work-lookups", () => ({
  useWorkLookups: () => ({
    agentNames: new Map([["writer", "Writer"]]),
    teamNames: new Map([["team", "Software"]]),
  }),
}));
rs.mock("@/components/workspace/work-board/work-page-frame", () => ({
  WorkPageFrame: ({ children }: { children: ReactNode }) => children,
}));
rs.mock("@/components/workspace/work-board/work-item-sheet", () => ({
  WorkItemSheet: ({
    itemId,
    footer,
  }: {
    itemId: string | null;
    footer: ReactNode;
  }) => itemId && <div data-testid="sheet">{footer}</div>,
}));

import { InboxPage } from "@/components/workspace/work-board/inbox-page";
import { I18nProvider } from "@/core/i18n/context";
import { enUS } from "@/core/i18n/locales/en-US";
import type { InboxEntry, WorkItem } from "@/core/work-board/types";

const copy = enUS.workBoard.inbox;
const at = "2026-12-22T10:00:00Z";
const ask = { code: "asks", agent: "writer", question: "Which address?" };

const item = (number: number, more: Partial<WorkItem>): WorkItem => ({
  id: `item-${number}`,
  number,
  key: `VF-${number}`,
  title: `Work ${number}`,
  description: "",
  project_id: null,
  parent_id: null,
  status: "blocked",
  priority: "medium",
  position: number,
  assignee_kind: "agent",
  assignee: "writer",
  reviewer_agent: null,
  source_thread_id: null,
  home_thread_id: null,
  phase: null,
  waiting_on: "user",
  blocked_reason: null,
  acceptance: true,
  model_name: null,
  history: [],
  running: false,
  created_at: at,
  updated_at: at,
  ...more,
});
const entryOf = (
  { id, key, title, waiting_on }: WorkItem,
  more: Partial<InboxEntry> = {},
): InboxEntry => ({
  kind: "work_item",
  id,
  key,
  title,
  reason: null,
  stop: null,
  waiting_on,
  thread_id: null,
  source_thread_id: null,
  updated_at: at,
  ...more,
});

const asked = item(1, {
  history: [{ at, kind: "blocked", stop: ask }],
});
const proposal = item(2, { waiting_on: "approval" });
const result = item(3, {
  waiting_on: "acceptance",
  assignee_kind: "team",
  assignee: "team",
});
const part = item(4, { parent_id: "item-3", status: "done", waiting_on: null });
const chat: InboxEntry = {
  kind: "thread",
  id: "chat",
  title: "Plan the week",
  reason: "waiting_for_input",
  thread_id: "chat",
  run_id: "run-1",
  updated_at: at,
};

beforeEach(() => {
  mocks.search = "";
  mocks.items = [asked, proposal, result, part];
  mocks.entries = [
    entryOf(proposal),
    entryOf(result, { source_thread_id: "source-chat" }),
    entryOf(asked, {
      stop: ask,
      reason: "writer asks: Which address?\nAnswer in its thread",
      thread_id: "worker-chat",
    }),
    chat,
  ];
  for (const mock of [
    mocks.replace,
    mocks.hideInboxChat,
    mocks.redoWorkItem,
    mocks.declineWorkItem,
    mocks.deleteWorkItem,
    mocks.toast.success,
    mocks.toast.error,
  ])
    mock.mockReset().mockResolvedValue({});
});
afterEach(cleanup);

const client = () =>
  new QueryClient({ defaultOptions: { queries: { retry: false } } });
const page = (queries: QueryClient) => (
  <QueryClientProvider client={queries}>
    <I18nProvider initialLocale="en-US">
      <InboxPage />
    </I18nProvider>
  </QueryClientProvider>
);
const row = (title: string) =>
  within(screen.getByRole("link", { name: title }).closest("li")!);
const menu = async (name: string) => {
  fireEvent.keyDown(
    await screen.findByRole("button", { name: enUS.workBoard.card.menu(name) }),
    { key: "Enter" },
  );
  return within(await screen.findByRole("menu"));
};

test("groups what waits and opens it in the inbox", async () => {
  render(page(client()));
  // Rows learn who works and how far it got from the board.
  await screen.findByText("Software");
  const heads = screen.getAllByRole("heading").map((head) => head.textContent);
  expect(heads).toEqual([
    `${copy.groups.answer} 2`,
    `${copy.groups.result} 1`,
    `${copy.groups.proposal} 1`,
  ]);
  const href = (title: string, name: string) =>
    row(title).getByRole("link", { name }).getAttribute("href");
  expect(href("Work 2", "Work 2")).toBe("/workspace/work/inbox?item=item-2");
  expect(href("Work 2", copy.open.approval)).toBe(
    "/workspace/work/inbox?item=item-2",
  );
  expect(href("Work 3", copy.open.acceptance)).toBe(
    "/workspace/work/inbox?item=item-3",
  );
  expect(href("Plan the week", copy.openThread)).toBe("/workspace/chats/chat");
  expect(
    row("Work 3").getByText(enUS.workBoard.card.subtasks(1, 1)),
  ).toBeTruthy();
  // The structured stop takes the place of the board's English text.
  const asks = enUS.workBoard.stops.asks("Writer");
  expect(row("Work 1").getByText(`${asks} Which address?`)).toBeTruthy();
  expect(screen.queryByText(/Answer in its thread/)).toBeNull();
});

test("answers a question in its row and keeps the words when that fails", async () => {
  const a = enUS.workBoard.actions;
  const queries = client();
  render(page(queries));
  const box = await screen.findByLabelText(a.answerLabel);
  // Only the question can be answered here; a question takes no empty answer.
  expect(screen.getAllByLabelText(a.answerLabel)).toHaveLength(1);
  const send = row("Work 1").getByRole("button", { name: a.sendAnswer });
  expect((send as HTMLButtonElement).disabled).toBe(true);
  mocks.redoWorkItem.mockRejectedValueOnce(new Error("Busy"));
  fireEvent.change(box, { target: { value: "Hai Ba Trung" } });
  fireEvent.click(send);
  await waitFor(() => expect(mocks.toast.error).toHaveBeenCalled());
  expect((box as HTMLTextAreaElement).value).toBe("Hai Ba Trung");
  // The row is gone as soon as the item runs again.
  const waiting = mocks.entries;
  mocks.redoWorkItem.mockImplementationOnce(async () => {
    mocks.entries = [chat];
  });
  fireEvent.click(send);
  await waitFor(() =>
    expect(mocks.toast.success).toHaveBeenCalledWith(a.redoStarted),
  );
  expect(mocks.redoWorkItem.mock.calls).toEqual([
    ["item-1", "Hai Ba Trung"],
    ["item-1", "Hai Ba Trung"],
  ]);
  expect(screen.queryByLabelText(a.answerLabel)).toBeNull();
  // When it asks again, the old answer is not in the box.
  mocks.entries = waiting;
  await queries.invalidateQueries();
  const again = await screen.findByLabelText(a.answerLabel);
  expect((again as HTMLTextAreaElement).value).toBe("");
});

test("leaves an approval to the agent's session", async () => {
  const held = item(1, {
    history: [{ at, kind: "blocked", stop: { code: "approval_open" } }],
  });
  mocks.items = [held];
  mocks.entries = [
    entryOf(held, {
      stop: { code: "approval_open" },
      thread_id: "worker-chat",
    }),
  ];
  render(page(client()));
  await screen.findByText("Writer");
  expect(
    screen.getByRole("link", { name: copy.openSession }).getAttribute("href"),
  ).toBe("/workspace/chats/worker-chat");
  expect(screen.queryByRole("textbox")).toBeNull();
});

test("hides the question of a chat and can take that back", async () => {
  render(page(client()));
  const items = await menu("Plan the week");
  expect(items.getAllByRole("menuitem")).toHaveLength(1);
  fireEvent.click(items.getByRole("menuitem", { name: copy.hide }));
  await waitFor(() => expect(mocks.toast.success).toHaveBeenCalled());
  const [text, { action }] = mocks.toast.success.mock.calls[0] as [
    string,
    { action: { label: string; onClick: () => void } },
  ];
  expect([text, action.label]).toEqual([copy.hidden, copy.undo]);
  action.onClick();
  await waitFor(() =>
    expect(mocks.hideInboxChat.mock.calls).toEqual([
      ["chat", "run-1"],
      ["chat", null],
    ]),
  );
});

test("drops a proposal and asks before it deletes a result", async () => {
  render(page(client()));
  await screen.findByText("Software");
  fireEvent.click(
    (await menu("VF-2")).getByRole("menuitem", {
      name: enUS.workBoard.actions.drop,
    }),
  );
  await waitFor(() =>
    expect(mocks.declineWorkItem.mock.calls).toEqual([["item-2"]]),
  );
  fireEvent.click(
    (await menu("VF-3")).getByRole("menuitem", {
      name: enUS.workBoard.sheet.delete,
    }),
  );
  const dialog = await screen.findByRole("dialog");
  expect(mocks.deleteWorkItem).not.toHaveBeenCalled();
  fireEvent.click(
    within(dialog).getByRole("button", {
      name: enUS.workBoard.sheet.deleteAction(1),
    }),
  );
  await waitFor(() =>
    expect(mocks.deleteWorkItem.mock.calls).toEqual([["item-3"]]),
  );
});

test("offers the next item once the open one is dealt with", async () => {
  mocks.search = "item=item-3";
  const queries = client();
  render(page(queries));
  await screen.findByRole("link", { name: "Work 3" });
  expect(screen.queryByRole("button", { name: copy.next })).toBeNull();
  mocks.entries = mocks.entries.filter(
    (entry) => (entry as InboxEntry).id !== "item-3",
  );
  await queries.invalidateQueries();
  fireEvent.click(await screen.findByRole("button", { name: copy.next }));
  expect(mocks.replace).toHaveBeenCalledWith(
    "/workspace/work/inbox?item=item-2",
    { scroll: false },
  );
});

test("links a finished improvement to its result", async () => {
  mocks.entries = [
    {
      kind: "harness_result",
      id: "hx_1",
      title: "Fix the report",
      reason: "review_result",
      thread_id: "chat",
      project_id: null,
      updated_at: at,
    } satisfies InboxEntry,
  ];
  render(page(client()));
  expect(
    (await screen.findByRole("link", { name: copy.openResult })).getAttribute(
      "href",
    ),
  ).toBe("/workspace/improve/hx_1");
  expect(screen.getByText(copy.reviewResult)).toBeTruthy();
});
