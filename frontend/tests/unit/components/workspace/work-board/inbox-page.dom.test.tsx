import { afterEach, expect, rs, test } from "@rstest/core";
import { cleanup, render, screen } from "@testing-library/react";

const mocks = rs.hoisted(() => ({ entries: [] as unknown[] }));
rs.mock("@/core/work-board/hooks", () => ({
  useWorkInbox: () => ({ data: { entries: mocks.entries }, isError: false }),
}));
rs.mock("@/components/workspace/work-board/work-page-frame", () => ({
  WorkPageFrame: ({ children }: { children: React.ReactNode }) => children,
}));

import { InboxPage } from "@/components/workspace/work-board/inbox-page";
import { I18nProvider } from "@/core/i18n/context";
import { enUS } from "@/core/i18n/locales/en-US";
import type { InboxEntry } from "@/core/work-board/types";

afterEach(cleanup);

test("links a blocked item to its card and to the chat that asks", () => {
  mocks.entries = [
    {
      kind: "work_item",
      id: "item-1",
      key: "VF-1",
      title: "Set the contact",
      reason: "writer asks: Which address?",
      waiting_on: "user",
      thread_id: "worker-chat",
      updated_at: "2026-12-22T10:00:00Z",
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
  expect(href(copy.openItem)).toBe("/workspace/work?item=item-1");
  expect(href(copy.openThread)).toBe("/workspace/chats/worker-chat");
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
