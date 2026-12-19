import { expect, test } from "@playwright/test";

import {
  handleRunStream,
  mockLangGraphAPI,
  MOCK_THREAD_ID,
} from "./utils/mock-api";

const MOCK_AGENTS = [
  {
    name: "test-agent",
    description: "A test agent for E2E tests",
    system_prompt: "You are a test agent.",
  },
  {
    name: "second-agent",
    description: "Another test agent for E2E tests",
    system_prompt: "You are another test agent.",
  },
];

const MOCK_SAMPLE_AGENT = {
  name: "sample",
  description: "Plan and revise content with a sample built-in agent.",
  model: null,
  tool_groups: ["file:read", "file:write"],
  skills: ["content-planning"],
  product: {
    id: "builtin:sample",
    display_name: "Sample",
    origin: "builtin",
    category: "create",
    icon: "files",
    status: "available",
    required_tools: [
      "sample_inspect",
      "sample_generate",
      "sample_edit",
      "sample_render",
    ],
    missing_requirements: [],
    degraded_requirements: [],
    readiness: [],
    data_access: ["thread_uploads", "thread_workspace", "thread_outputs"],
    starter_prompts: [
      "Inspect the supplied context and propose a content plan.",
    ],
    chat_extension: null,
    launch: {
      kind: "chat",
      path: "/workspace/agents/sample/chats/new",
      project_kind: null,
    },
    management: { can_edit: false, can_delete: false },
  },
};

test.describe("Agent chat", () => {
  test("model settings saved on an agent apply to its chats only", async ({
    page,
  }) => {
    const agent = {
      ...MOCK_AGENTS[0]!,
      model: null as string | null,
      thinking_enabled: null as boolean | null,
    };
    mockLangGraphAPI(page, { agents: [agent] });
    await page.route("**/api/models", (route) =>
      route.fulfill({
        json: {
          models: ["alpha", "beta"].map((name) => ({
            id: name,
            name,
            model: name,
            display_name: name,
            supports_thinking: true,
          })),
          token_usage: { enabled: false },
        },
      }),
    );
    let saved: Record<string, unknown> | undefined;
    await page.route("**/api/agents/test-agent", (route) => {
      if (route.request().method() !== "PUT") {
        return route.fallback();
      }
      saved = route.request().postDataJSON() as Record<string, unknown>;
      Object.assign(agent, saved);
      return route.fulfill({ json: agent });
    });
    const contexts: Record<string, unknown>[] = [];
    await page.route("**/runs/stream", (route) => {
      const body = route.request().postDataJSON() as {
        context: Record<string, unknown>;
      };
      contexts.push(body.context);
      return handleRunStream(route);
    });

    await page.goto("/workspace/agents");
    await page
      .getByRole("button", { name: "Model settings" })
      .click({ timeout: 15_000 });
    const dialog = page.getByRole("dialog", { name: "Model settings" });
    await dialog.getByRole("combobox").first().click();
    await page.getByRole("option", { name: "beta" }).click();
    await dialog.getByRole("spinbutton").first().fill("0.2");
    await dialog.getByRole("combobox").nth(1).click();
    await page.getByRole("option", { name: "Off" }).click();
    await dialog.getByRole("button", { name: "Save" }).click();
    await expect(dialog).toBeHidden();
    expect(saved).toEqual({
      model: "beta",
      model_settings: { temperature: 0.2, max_tokens: null },
      thinking_enabled: false,
      reasoning_effort: null,
    });

    for (const path of [
      "/workspace/agents/test-agent/chats/new",
      "/workspace/chats/new",
    ]) {
      await page.goto(path);
      const input = page.getByPlaceholder(/how can i assist you/i);
      await expect(input).toBeEnabled({ timeout: 15_000 });
      const sent = contexts.length;
      await input.fill("Hello");
      await input.press("Enter");
      await expect.poll(() => contexts.length).toBe(sent + 1);
    }
    expect(contexts[0]).toMatchObject({
      model_name: "beta",
      thinking_enabled: false,
    });
    expect(contexts[1]).toMatchObject({
      model_name: "alpha",
      thinking_enabled: true,
    });
  });

  test("agent gallery page loads and shows agents", async ({ page }) => {
    mockLangGraphAPI(page, { agents: MOCK_AGENTS });

    await page.goto("/workspace/agents");

    // The agent card should appear with the agent name
    await expect(page.getByText("test-agent")).toBeVisible({
      timeout: 15_000,
    });
  });

  test("built-in catalog works when custom Agent management is disabled", async ({
    page,
  }) => {
    mockLangGraphAPI(page, {
      agents: [MOCK_SAMPLE_AGENT],
      customAgentManagementEnabled: false,
    });

    await page.goto("/workspace/agents");

    await expect(
      page.getByLabel("All agents").getByText("Sample", { exact: true }),
    ).toBeVisible();
    await expect(page.getByRole("button", { name: "New Agent" })).toBeHidden();
    await page.getByRole("button", { name: "View Sample details" }).click();
    await expect(page.getByRole("heading", { name: "Sample" })).toBeVisible();
  });

  test("personal Agent runtime remains launchable when management is disabled", async ({
    page,
  }) => {
    mockLangGraphAPI(page, {
      agents: MOCK_AGENTS,
      customAgentManagementEnabled: false,
    });

    await page.goto("/workspace/agents/test-agent/chats/new");

    await expect(page.getByPlaceholder(/how can i assist you/i)).toBeVisible({
      timeout: 15_000,
    });
    await expect(page.getByRole("button", { name: "New Agent" })).toBeHidden();
  });

  test("agent catalog searches and persists pinned shortcuts", async ({
    page,
  }, testInfo) => {
    mockLangGraphAPI(page, {
      agents: [
        ...MOCK_AGENTS,
        {
          name: "research-agent",
          description: "Collects traceable sources",
        },
      ],
    });

    await page.goto("/workspace/agents");
    const search = page.getByRole("searchbox", { name: "Search agents" });
    await search.fill("traceable");
    await expect(page.getByText("research-agent")).toBeVisible();
    await expect(page.getByText("test-agent")).toBeHidden();

    await search.clear();
    await page.getByRole("button", { name: "Pin test-agent" }).click();
    await expect(page.getByRole("heading", { name: "Pinned" })).toBeVisible();
    await expect(
      page.getByRole("button", { name: "Unpin test-agent" }),
    ).toBeVisible();
    await expect(
      page
        .locator('[data-sidebar="content"]')
        .getByRole("link", { name: "test-agent" }),
    ).toBeVisible();
    await expect
      .poll(() =>
        page.evaluate(() =>
          localStorage.getItem("vassilflow.agents.pinned.default"),
        ),
      )
      .toContain("personal:test-agent");

    await page.reload();
    await expect(
      page.getByRole("button", { name: "Unpin test-agent" }),
    ).toBeVisible();
    if (process.env.CAPTURE_AGENT_CATALOG_SCREENSHOTS === "1") {
      await page.screenshot({
        path: testInfo.outputPath("agent-catalog-desktop.png"),
        fullPage: true,
      });
    }
  });

  test("agent catalog filters categories and opens the Sample profile", async ({
    page,
  }, testInfo) => {
    mockLangGraphAPI(page, {
      agents: [MOCK_SAMPLE_AGENT, ...MOCK_AGENTS],
    });

    await page.goto("/workspace/agents");
    await page.getByRole("combobox", { name: "All categories" }).click();
    await page.getByRole("option", { name: "Create" }).click();

    await expect(
      page.getByLabel("All agents").getByText("Sample", { exact: true }),
    ).toBeVisible();
    await expect(page.getByText("test-agent", { exact: true })).toBeHidden();

    await page.getByRole("button", { name: "View Sample details" }).click();
    await expect(page.getByRole("heading", { name: "Sample" })).toBeVisible();
    await expect(
      page.getByText("sample_render", { exact: true }),
    ).toBeVisible();
    await expect(
      page.getByText(
        "Inspect the supplied context and propose a content plan.",
      ),
    ).toBeVisible();
    await page.getByRole("button", { name: "Pin Sample" }).click();

    if (process.env.CAPTURE_AGENT_CATALOG_SCREENSHOTS === "1") {
      await page.screenshot({
        path: testInfo.outputPath("agent-sample-profile.png"),
        fullPage: true,
      });
    }

    await page.keyboard.press("Escape");
    await expect(page.getByRole("dialog")).toHaveCount(0);
    const sampleAgentShortcut = page.locator(
      '[data-sidebar="content"] a[href="/workspace/agents/sample/chats/new"]',
    );
    await expect(sampleAgentShortcut).toBeVisible();
    if (process.env.CAPTURE_AGENT_CATALOG_SCREENSHOTS === "1") {
      await page.screenshot({
        path: testInfo.outputPath("agent-sample-catalog-pinned.png"),
        fullPage: true,
      });
    }

    await page.locator('[data-sidebar="trigger"]').click();
    await expect(page.locator('[data-slot="sidebar"]')).toHaveAttribute(
      "data-state",
      "collapsed",
    );
    const collapsedSampleShortcut = sampleAgentShortcut;
    await expect(collapsedSampleShortcut).toBeVisible();
    await collapsedSampleShortcut.hover();
    await expect(page.getByRole("tooltip", { name: "Sample" })).toBeVisible();
    if (process.env.CAPTURE_AGENT_CATALOG_SCREENSHOTS === "1") {
      await page.screenshot({
        path: testInfo.outputPath("agent-sample-sidebar-collapsed.png"),
        fullPage: true,
      });
    }

    await page.getByRole("button", { name: "View Sample details" }).click();
    await page.getByRole("button", { name: "Chat", exact: true }).click();
    await expect(page).toHaveURL(/\/workspace\/agents\/sample\/chats\/new$/);
  });

  test("agent catalog remains usable without horizontal overflow on mobile", async ({
    page,
  }, testInfo) => {
    await page.setViewportSize({ width: 390, height: 844 });
    mockLangGraphAPI(page, {
      agents: [
        MOCK_SAMPLE_AGENT,
        ...MOCK_AGENTS,
        {
          name: "research-agent",
          description: "Collects traceable sources",
        },
        {
          name: "proposal-agent",
          description: "Builds account proposals",
        },
      ],
    });

    await page.goto("/workspace/agents");
    await expect(
      page.getByRole("searchbox", { name: "Search agents" }),
    ).toBeVisible();
    await expect(page.getByRole("button", { name: "New Agent" })).toBeVisible();
    await expect(
      page.getByRole("button", { name: "Pin test-agent" }),
    ).toBeVisible();

    const viewport = await page.evaluate(() => ({
      clientWidth: document.documentElement.clientWidth,
      scrollWidth: document.documentElement.scrollWidth,
    }));
    expect(viewport.scrollWidth).toBeLessThanOrEqual(viewport.clientWidth);

    if (process.env.CAPTURE_AGENT_CATALOG_SCREENSHOTS === "1") {
      await page.screenshot({
        path: testInfo.outputPath("agent-catalog-mobile.png"),
        fullPage: true,
      });
    }

    await page.getByRole("button", { name: "View Sample details" }).click();
    const profile = page.getByRole("dialog");
    await expect(
      profile.getByRole("heading", { name: "Sample" }),
    ).toBeVisible();
    const profileBox = await profile.boundingBox();
    expect(profileBox).not.toBeNull();
    expect(profileBox!.width).toBeLessThanOrEqual(390);

    if (process.env.CAPTURE_AGENT_CATALOG_SCREENSHOTS === "1") {
      await profile.screenshot({
        path: testInfo.outputPath("agent-sample-profile-mobile.png"),
      });
    }
  });

  test("agent chat page loads with input box", async ({ page }) => {
    mockLangGraphAPI(page, { agents: MOCK_AGENTS });

    await page.goto("/workspace/agents/test-agent/chats/new");

    // The prompt input textarea should be visible
    const textarea = page.getByPlaceholder(/how can i assist you/i);
    await expect(textarea).toBeVisible({ timeout: 15_000 });
  });

  test("agent chat page shows agent badge", async ({ page }) => {
    mockLangGraphAPI(page, { agents: MOCK_AGENTS });

    await page.goto("/workspace/agents/test-agent/chats/new");

    // The agent badge should display in the header (scoped to header to avoid
    // matching the welcome area which also shows the agent name)
    await expect(
      page.locator("header span", { hasText: "test-agent" }),
    ).toBeVisible({ timeout: 15_000 });
  });

  test("thread identity redirects a mismatched Agent route", async ({
    page,
  }) => {
    mockLangGraphAPI(page, {
      agents: MOCK_AGENTS,
      threads: [
        {
          thread_id: MOCK_THREAD_ID,
          assistant_id: "lead_agent",
          title: "Default Agent thread",
        },
      ],
    });

    await page.goto(`/workspace/agents/test-agent/chats/${MOCK_THREAD_ID}`);

    await expect(page).toHaveURL(
      new RegExp(`/workspace/chats/${MOCK_THREAD_ID}$`),
    );
  });

  test("legacy Agent thread remains reachable for server migration", async ({
    page,
  }) => {
    mockLangGraphAPI(page, {
      agents: MOCK_AGENTS,
      threads: [
        {
          thread_id: MOCK_THREAD_ID,
          assistant_id: "lead_agent",
          metadata: { agent_name: "test-agent" },
          title: "Legacy Agent thread",
        },
      ],
    });

    await page.goto(`/workspace/agents/test-agent/chats/${MOCK_THREAD_ID}`);

    await expect(page).toHaveURL(
      new RegExp(`/workspace/agents/test-agent/chats/${MOCK_THREAD_ID}$`),
    );
  });

  test("agent chat submits the canonical assistant id", async ({ page }) => {
    mockLangGraphAPI(page, { agents: MOCK_AGENTS });
    let streamBody: Record<string, unknown> | undefined;
    await page.route(
      /\/api\/langgraph\/(?:threads\/[^/]+\/)?runs\/stream(?:\?|$)/,
      (route) => {
        streamBody = route.request().postDataJSON() as Record<string, unknown>;
        return handleRunStream(route);
      },
    );

    await page.goto("/workspace/agents/test-agent/chats/new");
    const textarea = page.getByPlaceholder(/how can i assist you/i);
    await expect(textarea).toBeVisible({ timeout: 15_000 });
    await textarea.fill("Confirm the Agent contract");
    await textarea.press("Enter");

    await expect.poll(() => streamBody).toBeDefined();
    expect(streamBody?.assistant_id).toBe("test-agent");
    expect(
      (streamBody?.context as Record<string, unknown> | undefined)?.agent_name,
    ).toBeUndefined();
  });

  test("agent chat can regenerate its latest response", async ({ page }) => {
    const humanMessage = {
      type: "human",
      id: "msg-human-agent",
      content: [{ type: "text", text: "Original agent question" }],
    };
    const aiMessage = {
      type: "ai",
      id: "msg-ai-agent",
      content: "Custom agent response",
    };
    mockLangGraphAPI(page, {
      agents: MOCK_AGENTS,
      threads: [
        {
          thread_id: MOCK_THREAD_ID,
          title: "Agent conversation",
          agent_name: "test-agent",
          messages: [humanMessage, aiMessage],
        },
      ],
    });

    let prepareMessageId: string | undefined;
    let streamBody: Record<string, unknown> | undefined;
    await page.route(
      `**/api/threads/${MOCK_THREAD_ID}/runs/regenerate/prepare`,
      (route) => {
        prepareMessageId = (
          route.request().postDataJSON() as { message_id?: string }
        ).message_id;
        return route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            input: { messages: [humanMessage] },
            checkpoint: {
              checkpoint_id: "checkpoint-before-human",
              checkpoint_ns: "",
              checkpoint_map: null,
            },
            metadata: {
              regenerate_from_message_id: aiMessage.id,
              regenerate_from_run_id: `run-${MOCK_THREAD_ID}`,
              regenerate_checkpoint_id: "checkpoint-before-human",
            },
            target_run_id: `run-${MOCK_THREAD_ID}`,
          }),
        });
      },
    );
    await page.route(
      `**/api/langgraph/threads/${MOCK_THREAD_ID}/runs/stream`,
      (route) => {
        streamBody = route.request().postDataJSON() as Record<string, unknown>;
        return handleRunStream(route);
      },
    );

    await page.goto(`/workspace/agents/test-agent/chats/${MOCK_THREAD_ID}`);
    await expect(page.getByText(aiMessage.content)).toBeVisible({
      timeout: 15_000,
    });

    await page.getByRole("button", { name: "Regenerate" }).click();

    await expect.poll(() => prepareMessageId).toBe(aiMessage.id);
    await expect.poll(() => streamBody).toBeDefined();
    expect(streamBody).toMatchObject({
      assistant_id: "test-agent",
      checkpoint: {
        checkpoint_id: "checkpoint-before-human",
        checkpoint_ns: "",
        checkpoint_map: null,
      },
      metadata: {
        regenerate_from_message_id: aiMessage.id,
        regenerate_from_run_id: `run-${MOCK_THREAD_ID}`,
        regenerate_checkpoint_id: "checkpoint-before-human",
      },
      context: {
        thread_id: MOCK_THREAD_ID,
      },
    });
  });

  test("unavailable built-in Agent blocks old-thread input and regenerate", async ({
    page,
  }) => {
    const humanMessage = {
      type: "human",
      id: "msg-human-unavailable",
      content: [{ type: "text", text: "Original Sample request" }],
    };
    const aiMessage = {
      type: "ai",
      id: "msg-ai-unavailable",
      content: "Previous Sample response",
    };
    mockLangGraphAPI(page, {
      agents: [
        {
          ...MOCK_SAMPLE_AGENT,
          product: {
            ...MOCK_SAMPLE_AGENT.product,
            status: "unavailable",
            missing_requirements: ["sample.projects"],
          },
        },
      ],
      threads: [
        {
          thread_id: MOCK_THREAD_ID,
          title: "Unavailable Sample conversation",
          agent_name: "sample",
          messages: [humanMessage, aiMessage],
        },
      ],
    });

    await page.goto(`/workspace/agents/sample/chats/${MOCK_THREAD_ID}`);

    await expect(page.getByText(aiMessage.content)).toBeVisible({
      timeout: 15_000,
    });
    await expect(page.getByPlaceholder(/how can i assist you/i)).toBeDisabled();
    await expect(
      page.getByRole("button", { name: "Regenerate" }),
    ).toBeDisabled();
  });

  test("agent chat can edit and rerun its latest user message", async ({
    page,
  }) => {
    const humanMessage = {
      type: "human",
      id: "msg-human-agent",
      content: [{ type: "text", text: "Original agent question" }],
    };
    const replacementHumanMessage = {
      type: "human",
      id: "msg-human-agent-edited",
      content: [{ type: "text", text: "Edited agent question" }],
    };
    const aiMessage = {
      type: "ai",
      id: "msg-ai-agent",
      content: "Custom agent response",
    };
    const thread = {
      thread_id: MOCK_THREAD_ID,
      title: "Agent conversation",
      agent_name: "test-agent",
      messages: [humanMessage, aiMessage],
    };
    mockLangGraphAPI(page, {
      agents: MOCK_AGENTS,
      threads: [thread],
    });
    let prepareBody:
      | { human_message_id?: string; replacement_text?: string }
      | undefined;
    let streamBody: Record<string, unknown> | undefined;
    await page.route(
      `**/api/threads/${MOCK_THREAD_ID}/runs/edit-regenerate/prepare`,
      (route) => {
        prepareBody = route.request().postDataJSON() as {
          human_message_id?: string;
          replacement_text?: string;
        };
        return route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            input: { messages: [replacementHumanMessage] },
            checkpoint: {
              checkpoint_id: "checkpoint-before-human",
              checkpoint_ns: "",
              checkpoint_map: null,
            },
            metadata: {
              replay_kind: "edit",
              regenerate_from_message_id: aiMessage.id,
              regenerate_from_run_id: `run-${MOCK_THREAD_ID}`,
              regenerate_checkpoint_id: "checkpoint-before-human",
              edit_from_message_id: humanMessage.id,
              edit_message_id: replacementHumanMessage.id,
            },
            target_run_id: `run-${MOCK_THREAD_ID}`,
            replacement_human_message_id: replacementHumanMessage.id,
            source_message_ids: [humanMessage.id, aiMessage.id],
          }),
        });
      },
    );
    await page.route(
      `**/api/langgraph/threads/${MOCK_THREAD_ID}/runs/stream`,
      (route) => {
        streamBody = route.request().postDataJSON() as Record<string, unknown>;
        // The server state now holds the edited turn instead of the original.
        thread.messages = [
          replacementHumanMessage,
          { type: "ai", id: "msg-ai-1", content: "Hello from VassilFlow!" },
        ];
        return handleRunStream(route);
      },
    );

    await page.goto(`/workspace/agents/test-agent/chats/${MOCK_THREAD_ID}`);
    await expect(page.getByText("Original agent question")).toBeVisible({
      timeout: 15_000,
    });

    const humanTurn = page.getByText("Original agent question");
    await humanTurn.hover();
    await page.getByRole("button", { name: "Edit and rerun" }).click();

    const editor = page.locator("textarea").first();
    await expect(editor).toHaveValue("Original agent question");
    await editor.fill("Edited agent question");
    await page.getByRole("button", { name: "Update and rerun" }).click();

    await expect
      .poll(() => prepareBody)
      .toEqual({
        human_message_id: humanMessage.id,
        replacement_text: "Edited agent question",
      });
    await expect.poll(() => streamBody).toBeDefined();
    expect(streamBody).toMatchObject({
      input: { messages: [replacementHumanMessage] },
      checkpoint: {
        checkpoint_id: "checkpoint-before-human",
        checkpoint_ns: "",
        checkpoint_map: null,
      },
      metadata: {
        replay_kind: "edit",
        regenerate_from_message_id: aiMessage.id,
        regenerate_from_run_id: `run-${MOCK_THREAD_ID}`,
        regenerate_checkpoint_id: "checkpoint-before-human",
        edit_from_message_id: humanMessage.id,
        edit_message_id: replacementHumanMessage.id,
      },
      context: {
        thread_id: MOCK_THREAD_ID,
      },
    });
    await expect(page.getByText("Edited agent question")).toBeVisible();
    await expect(page.getByText("Original agent question")).not.toBeVisible();
    await expect(page.getByText("Hello from VassilFlow!")).toBeVisible();
  });

  test("keeps new-chat drafts isolated between agents", async ({ page }) => {
    mockLangGraphAPI(page, { agents: MOCK_AGENTS });
    const textarea = page.getByPlaceholder(/how can i assist you/i);

    await page.goto("/workspace/agents/test-agent/chats/new");
    await expect(textarea).toBeVisible({ timeout: 15_000 });
    await textarea.fill("Draft for the first agent");

    await page.goto("/workspace/agents/second-agent/chats/new");
    await expect(textarea).toBeVisible({ timeout: 15_000 });
    await expect(textarea).toHaveValue("");

    await page.goto("/workspace/agents/test-agent/chats/new");
    await expect(textarea).toHaveValue("Draft for the first agent");
  });
});
