import { beforeEach, describe, expect, it, rs } from "@rstest/core";

rs.mock("@/core/api/fetcher", () => ({ fetch: rs.fn() }));
rs.mock("@/core/config", () => ({ getBackendBaseURL: () => "" }));

import { fetch } from "@/core/api/fetcher";
import {
  fetchConversationReferencesCapability,
  fetchScheduledTasksFeature,
  fetchSubagentBatchesCapability,
  fetchThreadActivityFeature,
  fetchWorkBoardEnabled,
  normalizeHarnessSettings,
} from "@/core/features/api";

const mockedFetch = rs.mocked(fetch);

function jsonResponse(body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status: 200,
    headers: { "Content-Type": "application/json" },
  });
}

beforeEach(() => {
  mockedFetch.mockReset();
});

describe("subagent batch feature capability", () => {
  it("keeps repository and worker availability independent", async () => {
    mockedFetch.mockResolvedValueOnce(
      jsonResponse({
        agents_api: { enabled: true },
        subagent_batches: {
          enabled: false,
          repository_available: true,
          worker_running: false,
          max_running: 3,
        },
      }),
    );

    await expect(fetchSubagentBatchesCapability()).resolves.toEqual({
      repositoryAvailable: true,
      workerRunning: false,
      maxRunning: 3,
    });
  });

  it("falls back to the legacy enabled flag during rolling upgrades", async () => {
    mockedFetch.mockResolvedValueOnce(
      jsonResponse({
        agents_api: { enabled: true },
        subagent_batches: { enabled: true, max_running: 4 },
      }),
    );

    await expect(fetchSubagentBatchesCapability()).resolves.toEqual({
      repositoryAvailable: true,
      workerRunning: true,
      maxRunning: 4,
    });
  });
});

describe("conversation references feature capability", () => {
  it("reports the flag and the per-run cap", async () => {
    mockedFetch.mockResolvedValueOnce(
      jsonResponse({
        agents_api: { enabled: true },
        conversation_references: { enabled: true, max_references: 3 },
      }),
    );

    await expect(fetchConversationReferencesCapability()).resolves.toEqual({
      enabled: true,
      maxReferences: 3,
    });
  });

  it("treats a backend without the field as disabled", async () => {
    mockedFetch.mockResolvedValueOnce(
      jsonResponse({ agents_api: { enabled: true } }),
    );

    await expect(fetchConversationReferencesCapability()).resolves.toEqual({
      enabled: false,
      maxReferences: 0,
    });
  });

  it("never reports a cap below zero or a non-numeric one", async () => {
    mockedFetch.mockResolvedValueOnce(
      jsonResponse({
        agents_api: { enabled: true },
        conversation_references: { enabled: true, max_references: "3" },
      }),
    );

    await expect(fetchConversationReferencesCapability()).resolves.toEqual({
      enabled: true,
      maxReferences: 0,
    });
  });
});

it.each([
  ["missing", undefined, false],
  ["disabled", false, false],
  ["malformed", "true", false],
  ["enabled", true, true],
] as const)(
  "reports sidebar run status independently of thread activity: %s",
  async (_case, sidebar_run_status, enabled) => {
    mockedFetch.mockResolvedValueOnce(
      jsonResponse({
        agents_api: { enabled: true },
        thread_activity: { available: false },
        sidebar_run_status,
      }),
    );
    await expect(fetchThreadActivityFeature()).resolves.toEqual({
      available: false,
      sidebarRunStatus: enabled,
    });
  },
);

describe("scheduled tasks feature", () => {
  it("reads the scheduled_tasks block", async () => {
    mockedFetch.mockResolvedValueOnce(
      jsonResponse({
        agents_api: { enabled: true },
        scheduled_tasks: {
          available: true,
          running: false,
          tool_enabled: false,
          group_notifications: true,
          min_interval_seconds: 30,
        },
      }),
    );
    await expect(fetchScheduledTasksFeature()).resolves.toEqual({
      available: true,
      running: false,
      toolEnabled: false,
      groupNotifications: true,
      minIntervalSeconds: 30,
    });
  });

  it("assumes a working page without the chat tool when the block is missing", async () => {
    mockedFetch.mockResolvedValueOnce(
      jsonResponse({ agents_api: { enabled: true } }),
    );
    await expect(fetchScheduledTasksFeature()).resolves.toEqual({
      available: true,
      running: true,
      toolEnabled: false,
      groupNotifications: false,
      minIntervalSeconds: 60,
    });
  });

  it("fills missing or malformed fields with the defaults", async () => {
    mockedFetch.mockResolvedValueOnce(
      jsonResponse({
        agents_api: { enabled: true },
        scheduled_tasks: {
          available: false,
          min_interval_seconds: "10",
          group_notifications: "true",
        },
      }),
    );
    await expect(fetchScheduledTasksFeature()).resolves.toEqual({
      available: false,
      running: true,
      toolEnabled: false,
      groupNotifications: false,
      minIntervalSeconds: 60,
    });
  });
});

describe("work board feature", () => {
  it.each([
    ["on", { work_board: true }, true],
    ["off", { work_board: false }, false],
    ["missing on an older backend", {}, false],
    ["malformed", { work_board: "yes" }, false],
  ])("reads the flag when %s", async (_case, block, enabled) => {
    mockedFetch.mockResolvedValueOnce(
      jsonResponse({ agents_api: { enabled: true }, ...block }),
    );
    await expect(fetchWorkBoardEnabled()).resolves.toBe(enabled);
  });
});

describe("normalizeHarnessSettings", () => {
  it("is null for a server without the harness block", () => {
    expect(
      normalizeHarnessSettings({ agents_api: { enabled: false } }),
    ).toBeNull();
  });

  it("reads only exact true values as on and keeps a positive re-arm share", () => {
    expect(
      normalizeHarnessSettings({
        agents_api: { enabled: false },
        harness: {
          progress_guard: true,
          step_budget: true,
          compaction_rearm_fraction: 0.5,
          handoff_sections: false,
          write_check: true,
          run_verdict: true,
          judge: "yes" as unknown as boolean,
          data_policy: "local_only",
          harness_search: false,
          harness_search_max_k: 4,
          harness_search_profile: "optimized",
          model_routing: true,
          auto_delegate: "yes" as unknown as boolean,
          parallel_subtasks: 3,
        },
      }),
    ).toEqual({
      progressGuard: true,
      stepBudget: true,
      compactionRearmFraction: 0.5,
      handoffSections: false,
      writeCheck: true,
      runVerdict: true,
      judge: false,
      dataPolicy: "local_only",
      harnessSearch: false,
      harnessSearchMaxK: 4,
      harnessSearchProfile: "optimized",
      modelRouting: true,
      autoDelegate: false,
      parallelSubtasks: 3,
    });
  });

  it("treats a missing, zero or unknown value as off", () => {
    const settings = normalizeHarnessSettings({
      agents_api: { enabled: false },
      harness: { compaction_rearm_fraction: 0, data_policy: "everything" },
    });
    expect(settings?.compactionRearmFraction).toBeNull();
    expect(settings?.dataPolicy).toBe("any");
    expect(settings?.progressGuard).toBe(false);
    expect(settings?.parallelSubtasks).toBe(1);
    expect(settings?.harnessSearchMaxK).toBe(1);
  });
});
