import { expect, test, type Page, type Route } from "@playwright/test";

import type { WorkItem, WorkItemDetail } from "@/core/work-board/types";

import { MOCK_THREAD_ID, mockLangGraphAPI } from "./utils/mock-api";
import { expectNoRawIdentifiers } from "./utils/readable";

const HOME_THREAD_ID = "00000000-0000-0000-0000-0000000000b1";
const REVIEW_THREAD_ID = "00000000-0000-0000-0000-0000000000b2";
const AT = "2026-12-22T10:00:00Z";

function item(overrides: Partial<WorkItem>): WorkItem {
  return {
    id: "item-1",
    number: 1,
    key: "VF-1",
    title: "Weekly report",
    description: "One page with the numbers of the week and a chart.",
    project_id: null,
    parent_id: null,
    depends_on: null,
    status: "todo",
    priority: "medium",
    position: 1,
    assignee_kind: "agent",
    assignee: "lead_agent",
    assignee_model: "mock-model",
    reviewer_agent: "demo-reviewer",
    source_thread_id: null,
    home_thread_id: null,
    phase: null,
    waiting_on: null,
    blocked_reason: null,
    acceptance: true,
    model_name: null,
    history: [],
    running: false,
    created_at: AT,
    updated_at: AT,
    ...overrides,
  };
}

const part = (id: string, key: string, more: Partial<WorkItem>) =>
  item({
    id,
    key,
    parent_id: "item-1",
    depends_on: [],
    description: "",
    ...more,
  });

function proposal(): WorkItemDetail {
  return {
    ...item({
      status: "blocked",
      waiting_on: "approval",
      source_thread_id: MOCK_THREAD_ID,
      history: [{ at: AT, kind: "proposed" }],
    }),
    subtasks: [
      part("a", "VF-2", { title: "Collect the numbers" }),
      part("b", "VF-3", { title: "Draw the chart" }),
      part("c", "VF-4", {
        title: "Write the page",
        assignee: "demo-writer",
        depends_on: ["a", "b"],
      }),
    ],
  };
}

const worked = (round: number) => ({
  at: AT,
  kind: "work",
  round,
  status: "success",
  verdict: "success",
  thread_id: HOME_THREAD_ID,
});
const reviewed = (round: number, decision: string, notes: string) => ({
  at: AT,
  kind: "review",
  round,
  agent: "demo-reviewer",
  decision,
  notes,
  thread_id: REVIEW_THREAD_ID,
});

function ready(): WorkItemDetail {
  const base = proposal();
  return {
    ...base,
    waiting_on: "acceptance",
    home_thread_id: HOME_THREAD_ID,
    history: [
      ...(base.history ?? []),
      { at: AT, kind: "approved" },
      { at: AT, kind: "ready", changed: ["outputs/report.md"] },
    ],
    subtasks: base.subtasks.map((subtask) => ({
      ...subtask,
      status: "done",
      home_thread_id: HOME_THREAD_ID,
      history: [
        worked(1),
        reviewed(1, "CHANGES", "The total does not match the table."),
        worked(2),
        reviewed(2, "APPROVE", "The numbers match."),
      ],
    })),
  };
}

/** One work item behind the routes of the board; `decide` answers a POST. */
async function openChat(
  page: Page,
  first: WorkItemDetail,
  decide: (action: string, body: unknown) => WorkItemDetail | Response = () =>
    first,
) {
  let current = first;
  const calls: { action: string; body: unknown }[] = [];
  mockLangGraphAPI(page, {
    threads: [
      {
        thread_id: MOCK_THREAD_ID,
        title: "Report",
        messages: [
          { type: "human", id: "h1", content: "Prepare the weekly report" },
          {
            type: "ai",
            id: "a1",
            content: "",
            tool_calls: [
              { id: "c1", name: "propose_work", args: { title: "Report" } },
            ],
          },
          {
            type: "tool",
            id: "t1",
            name: "propose_work",
            tool_call_id: "c1",
            content: JSON.stringify({
              work_item: { id: "item-1", key: "VF-1", title: "Weekly report" },
            }),
          },
          { type: "ai", id: "a2", content: "Here is the plan." },
        ],
      },
      {
        thread_id: HOME_THREAD_ID,
        title: "Session of the writer",
        metadata: { work_board_role: "home", work_board_item: "item-1" },
        messages: [{ type: "ai", id: "s1", content: "I wrote the page." }],
      },
    ],
  });
  await page.route("**/api/features", async (route) => {
    await route.fulfill({
      json: { agents_api: { enabled: true }, work_board: true },
    });
  });
  const inbox = () =>
    current.status === "blocked"
      ? [
          {
            kind: "work_item",
            id: current.id,
            key: current.key,
            title: current.title,
            reason: current.blocked_reason,
            waiting_on: current.waiting_on,
            thread_id: current.home_thread_id,
            source_thread_id: current.source_thread_id,
            updated_at: current.updated_at,
          },
        ]
      : [];
  await page.route("**/api/work/**", async (route: Route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname.replace("/api/work/", "");
    if (request.method() === "GET") {
      const { subtasks, ...top } = current;
      const answers: Record<string, unknown> = {
        inbox: { entries: inbox() },
        items: { items: [top, ...subtasks], agents_working: 0 },
        "items/item-1": current,
        teams: { teams: [] },
        agents: {
          agents: ["demo-writer", "demo-reviewer"].map((name) => ({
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
          })),
        },
      };
      return route.fulfill({ json: answers[path] ?? {} });
    }
    const action = path.split("/").at(-1)!;
    const body: unknown = request.postData() ? request.postDataJSON() : null;
    calls.push({ action, body });
    const answer = decide(action, body);
    if (answer instanceof Response) {
      return route.fulfill({
        status: answer.status,
        contentType: "application/json",
        body: await answer.text(),
      });
    }
    current = answer;
    return route.fulfill({ json: current });
  });
  await page.goto(`/workspace/chats/${MOCK_THREAD_ID}`);
  return calls;
}

const card = (page: Page) => page.getByTestId("work-proposal-card");

test("a proposal is approved, its result accepted next to the user's own file", async ({
  page,
}) => {
  const calls = await openChat(page, proposal(), (action, body) => {
    if (action === "start") return ready();
    if (!(body as { keep_both: boolean }).keep_both) {
      return Response.json(
        {
          detail: {
            code: "files_changed",
            message: "The chat changed the same files",
            files: ["outputs/report.md"],
          },
        },
        { status: 409 },
      );
    }
    const done = ready();
    return {
      ...done,
      status: "done",
      waiting_on: null,
      history: [
        ...(done.history ?? []),
        {
          at: AT,
          kind: "accepted",
          delivered: true,
          files: [],
          aside: ["outputs/VF-1/outputs/report.md"],
        },
      ],
    };
  });

  await expect(card(page)).toHaveAttribute("data-state", "approval");
  await expect(card(page).getByTestId("work-parts")).toContainText(
    "after VF-2, VF-3",
  );
  await expectNoRawIdentifiers(card(page));
  // The chat and the Inbox say that something waits, without opening either.
  await expect(page.getByTestId("work-waiting-marker")).toBeVisible();
  await expect(page.getByTestId("work-inbox-count")).toContainText("1");

  await card(page).getByRole("button", { name: "Approve and run" }).click();
  await expect(card(page)).toHaveAttribute("data-state", "acceptance");
  await expect(
    card(page).getByRole("link", { name: "outputs/report.md" }),
  ).toHaveAttribute("href", new RegExp(`/threads/${HOME_THREAD_ID}/`));

  await card(page)
    .getByRole("button", { name: /attempts? of VF-2/i })
    .click();
  await expect(card(page)).toContainText("The total does not match the table.");

  await card(page).getByRole("button", { name: "Accept result" }).click();
  await page
    .getByRole("dialog")
    .getByRole("button", { name: /keep both/i })
    .click();
  await expect(card(page)).toHaveAttribute("data-state", "done");
  await expect(page.getByTestId("work-waiting-marker")).toHaveCount(0);
  expect(calls).toEqual([
    { action: "start", body: null },
    { action: "accept", body: { keep_both: false } },
    { action: "accept", body: { keep_both: true } },
  ]);
});

test("an agent's session leads back to its item on the board", async ({
  page,
}) => {
  await openChat(page, ready());
  await page.goto(`/workspace/chats/${HOME_THREAD_ID}`);
  await page.getByRole("link", { name: "Back to the work item" }).click();
  await page.waitForURL("**/workspace/work?item=item-1");
  await expect(
    page.getByRole("dialog").getByRole("button", { name: "Accept result" }),
  ).toBeVisible();
});

test("the card fits a phone and its editor saves one change", async ({
  page,
}) => {
  await page.setViewportSize({ width: 375, height: 812 });
  const calls = await openChat(page, proposal());
  await card(page).getByRole("button", { name: "Edit", exact: true }).click();
  const editor = page.getByRole("dialog");
  await editor.getByLabel("Title").first().fill("Short report");
  await editor.getByRole("button", { name: "Save", exact: true }).click();
  await expect(editor).toHaveCount(0);
  expect(calls).toEqual([
    { action: "item-1", body: { title: "Short report" } },
  ]);
  expect(
    await card(page).evaluate((node) => node.scrollWidth - node.clientWidth),
  ).toBeLessThanOrEqual(0);
});
