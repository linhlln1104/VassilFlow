import { afterEach, expect, rs, test } from "@rstest/core";
import { cleanup, render, screen } from "@testing-library/react";

const mocks = rs.hoisted(() => ({ entries: [] as unknown[] }));
rs.mock("@/core/work-board/hooks", () => ({
  useWorkInbox: () => ({ data: { entries: mocks.entries }, isError: false }),
}));
rs.mock("@/components/workspace/work-board/use-work-lookups", () => ({
  useWorkLookups: () => ({ agentNames: new Map([["writer", "Writer"]]) }),
}));
rs.mock("@/components/workspace/work-board/work-page-frame", () => ({
  WorkPageFrame: ({ children }: { children: React.ReactNode }) => children,
}));

import { InboxPage } from "@/components/workspace/work-board/inbox-page";
import { I18nProvider } from "@/core/i18n/context";
import { enUS } from "@/core/i18n/locales/en-US";
import type { InboxEntry } from "@/core/work-board/types";

afterEach(cleanup);

test("says what each item needs and leads there", () => {
  mocks.entries = [
    {
      kind: "work_item",
      id: "item-1",
      key: "VF-1",
      title: "Set the contact",
      reason: "writer asks: Which address?\nAnswer in its thread",
      stop: { code: "asks", agent: "writer", question: "Which address?" },
      waiting_on: "user",
      thread_id: "worker-chat",
      source_thread_id: "source-chat",
      updated_at: "2026-12-22T10:00:00Z",
    } satisfies InboxEntry,
    {
      kind: "work_item",
      id: "item-2",
      key: "VF-2",
      title: "Write the report",
      reason: null,
      stop: null,
      waiting_on: "approval",
      thread_id: null,
      source_thread_id: null,
      updated_at: "2026-12-22T09:00:00Z",
    } satisfies InboxEntry,
    {
      kind: "work_item",
      id: "item-3",
      key: "VF-3",
      title: "Draw the chart",
      reason: null,
      waiting_on: "acceptance",
      thread_id: "chart-session",
      source_thread_id: null,
      updated_at: "2026-12-22T08:00:00Z",
    } satisfies InboxEntry,
  ];
  render(
    <I18nProvider initialLocale="en-US">
      <InboxPage />
    </I18nProvider>,
  );
  const copy = enUS.workBoard.inbox;
  const href = (name: string) =>
    screen.getByRole("link", { name }).getAttribute("href");
  expect(href(copy.open.user)).toBe("/workspace/work?item=item-1");
  expect(href(copy.openThread)).toBe("/workspace/chats/source-chat");
  // Only a question or an error stands in the agent's own session.
  expect(href(copy.openSession)).toBe("/workspace/chats/worker-chat");
  expect(href(copy.open.approval)).toBe("/workspace/work?item=item-2");
  expect(href(copy.open.acceptance)).toBe("/workspace/work?item=item-3");
  // The structured stop takes the place of the board's English text.
  const asks = enUS.workBoard.stops.asks("Writer");
  expect(screen.getByText(`${asks} Which address?`)).toBeTruthy();
  expect(screen.queryByText(/Answer in its thread/)).toBeNull();
  for (const need of ["user", "approval", "acceptance"] as const) {
    expect(screen.getByText(copy.needs[need])).toBeTruthy();
  }
});

test("links a finished improvement to its result", () => {
  mocks.entries = [
    {
      kind: "harness_result",
      id: "hx_1",
      title: "Fix the report",
      reason: "review_result",
      thread_id: "chat",
      project_id: null,
      updated_at: "2026-12-22T10:00:00Z",
    } satisfies InboxEntry,
  ];
  render(
    <I18nProvider initialLocale="en-US">
      <InboxPage />
    </I18nProvider>,
  );
  const copy = enUS.workBoard.inbox;
  expect(screen.getByText("Fix the report")).toBeTruthy();
  expect(screen.getByText(new RegExp(copy.reviewResult))).toBeTruthy();
  expect(
    screen.getByRole("link", { name: copy.openResult }).getAttribute("href"),
  ).toBe("/workspace/improve/hx_1");
});
