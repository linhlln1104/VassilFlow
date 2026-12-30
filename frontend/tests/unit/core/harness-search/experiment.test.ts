import type { Message } from "@langchain/langgraph-sdk";
import { describe, expect, it } from "@rstest/core";

import {
  experimentCost,
  experimentFailure,
  experimentProgress,
  experimentRunContext,
  experimentsRefetchInterval,
  experimentStatus,
  HARNESS_SEARCH_POLL_MS,
  groupOfExperiment,
  leftResult,
  levelOf,
  pathList,
  previewableFirst,
  productOf,
  resultLabels,
  runOfLabel,
  shortTask,
  stepCount,
} from "@/core/harness-search/experiment";
import { lastUserRequest } from "@/core/harness-search/last-request";
import type {
  ExperimentState,
  ExperimentStage,
  ExperimentSummary,
  Rollout,
} from "@/core/harness-search/types";

function rollout(label: string, over: Partial<Rollout> = {}): Rollout {
  return {
    label,
    thread_id: `t-${label}`,
    run_id: "r",
    status: "success",
    stop_reason: null,
    verification: null,
    changed: [],
    final_text: "Done",
    artifacts: [],
    error: "",
    seconds: 1,
    tokens: 0,
    ...over,
  };
}

const rolloutsOf = (...items: Rollout[]) =>
  Object.fromEntries(items.map((item) => [item.label, item]));

describe("list", () => {
  it("makes a title from the first sentence", () => {
    expect(shortTask("Fix the report. Then send it.")).toBe("Fix the report");
    expect(shortTask("Build version 2.5 of it\nwith tests")).toBe(
      "Build version 2.5 of it",
    );
    // A list number is no title.
    expect(shortTask("1. Read the notes")).toBe("1. Read the notes");
    const long = shortTask("word ".repeat(60));
    expect(long.length).toBeLessThanOrEqual(91);
    expect(long.endsWith("word…")).toBe(true);
  });

  it("puts an experiment where the user looks for it", () => {
    const group = (over: Partial<ExperimentSummary>) =>
      groupOfExperiment({ state: "succeeded", ...over } as ExperimentSummary);
    expect(group({ chosen: "agg1" })).toBe("waiting");
    // The result may be chosen while the closing note is written.
    expect(group({ chosen: "agg1", state: "running" })).toBe("waiting");
    expect(group({ outcome: "selection_failed", candidates: ["base1"] })).toBe(
      "waiting",
    );
    expect(group({ state: "queued" })).toBe("active");
    expect(group({ chosen: "agg1", source_title: null })).toBe("done");
    expect(group({ outcome: "no_result" })).toBe("done");
  });

  it("knows the two levels and how many steps they take", () => {
    const quick = { profile: "optimized", mode: "focused", k: 1 } as const;
    expect(levelOf(quick)).toBe("quick");
    expect(levelOf({ ...quick, k: 2 })).toBe("thorough");
    expect(levelOf({ ...quick, k: 3 })).toBeNull();
    expect(stepCount({ ...quick, k: 2 })).toBeGreaterThan(stepCount(quick));
  });

  it("shows what can be looked at before source files", () => {
    expect(
      previewableFirst(["a.py", "b.csv", "c.html", "d.js", "e.png"]),
    ).toEqual(["c.html", "e.png", "b.csv", "a.py", "d.js"]);
  });
});

describe("polling", () => {
  it.each<[ExperimentState, number | false]>([
    ["queued", HARNESS_SEARCH_POLL_MS],
    ["running", HARNESS_SEARCH_POLL_MS],
    ["succeeded", false],
    ["failed", false],
    ["cancelled", false],
    ["interrupted", false],
  ])("for a %s experiment", (state, interval) => {
    expect(experimentsRefetchInterval([{ state }])).toBe(interval);
  });

  it("stays off before the first answer", () => {
    expect(experimentsRefetchInterval(undefined)).toBe(false);
    expect(experimentsRefetchInterval([])).toBe(false);
  });
});

describe("cost and run settings", () => {
  it("counts runs and sessions", () => {
    expect(experimentCost(1)).toEqual({
      runs: 4,
      editing: 3,
      picking: 0,
      closing: 1,
    });
    expect(experimentCost(3)).toEqual({
      runs: 12,
      editing: 9,
      picking: 1,
      closing: 1,
    });
  });

  it("counts the optimized profile's choice and the focused mode's runs", () => {
    expect(experimentCost(1, "parallel", "optimized").picking).toBe(1);
    expect(experimentCost(2, "focused", "optimized")).toEqual({
      runs: 5,
      editing: 2,
      picking: 1,
      closing: 1,
    });
    const { phases, total } = experimentProgress({
      k: 1,
      mode: "focused",
      profile: "optimized",
      state: "running",
      result: { rollouts: rolloutsOf(rollout("base1"), rollout("base2")) },
    });
    // Three runs, one editing session, the choice and the closing note.
    expect(total).toBe(6);
    expect(phases.map((phase) => phase.phase)).toEqual([
      "plain",
      "combine",
      "final",
      "choose",
      "learn",
    ]);
    expect(phases.find((phase) => phase.current)?.phase).toBe("combine");
    expect(runOfLabel("fix1")).toEqual({ kind: "final", index: 1 });
  });

  it("reads the host's check of a result and an older record without one", () => {
    expect(productOf(rollout("base1", { product: "partial" }))).toBe("partial");
    expect(productOf(rollout("base1"))).toBe("valid");
    expect(productOf(rollout("base1", { final_text: " " }))).toBe("none");
    // The whole plain run is shown, not the one that broke off.
    const record = {
      result: {
        rollouts: rolloutsOf(
          rollout("base1", { product: "partial" }),
          rollout("base2", { product: "valid" }),
        ),
      },
    };
    expect(resultLabels(record).plain).toBe("base2");
    expect(pathList(" outputs/a.csv,\noutputs/b.md, outputs/a.csv,")).toEqual([
      "outputs/a.csv",
      "outputs/b.md",
    ]);
  });

  it("passes on only the run settings an experiment accepts", () => {
    expect(
      experimentRunContext({
        thread_id: "t1",
        model_name: "big",
        model_strategy: "auto",
        thinking_enabled: false,
        reasoning_effort: undefined,
        mode_default_fields: ["is_plan_mode"],
      }),
    ).toEqual({
      model_name: "big",
      thinking_enabled: false,
      mode_default_fields: ["is_plan_mode"],
    });
  });
});

describe("experimentProgress", () => {
  const stage = {} as ExperimentStage;

  it("starts with the plain run and has no choice at size one", () => {
    const progress = experimentProgress({
      k: 1,
      mode: "parallel",
      state: "running",
    });
    expect(progress.done).toBe(0);
    // 4 runs, 3 editing sessions and the closing note.
    expect(progress.total).toBe(8);
    expect(progress.phases.map((phase) => phase.phase)).not.toContain("choose");
    expect(progress.phases.find((phase) => phase.current)?.phase).toBe("plain");
  });

  it("follows the rounds of a sequential experiment", () => {
    const progress = experimentProgress({
      k: 2,
      mode: "sequential",
      state: "running",
      result: {
        rollouts: rolloutsOf(
          ...["base1", "base2", "inv1", "dom1", "c1"].map((label) =>
            rollout(label),
          ),
        ),
        stages: { inv1: stage, dom1: stage, c1: stage },
      },
    });
    // Round two starts with editing again, although trials of round one ran.
    expect(progress.phases.find((phase) => phase.current)?.phase).toBe("edit");
    expect(progress.done).toBe(8);
    expect(progress.total).toBe(16);
  });

  it("marks no current step once the experiment is over", () => {
    const progress = experimentProgress({
      k: 1,
      mode: "parallel",
      state: "cancelled",
      result: { rollouts: rolloutsOf(rollout("base1")) },
    });
    expect(progress.phases.some((phase) => phase.current)).toBe(false);
  });
});

describe("status", () => {
  it.each([
    [{ state: "queued" }, "queued"],
    [{ state: "running", outcome: "running" }, "running"],
    // The offer can come while the closing note is still written.
    [{ state: "running", chosen: "agg1" }, "ready"],
    [{ state: "succeeded", outcome: "completed", chosen: "agg1" }, "ready"],
    [{ state: "succeeded", outcome: "no_result" }, "no_result"],
    [{ state: "succeeded", outcome: "budget_exhausted" }, "budget_exhausted"],
    [{ state: "failed", outcome: "base_failed" }, "base_failed"],
    // A cancelled record keeps the outcome it had while running.
    [{ state: "cancelled", outcome: "running" }, "cancelled"],
    [{ state: "interrupted", outcome: "running" }, "interrupted"],
    [{ state: "failed" }, "failed"],
    [
      {
        state: "succeeded",
        chosen: "agg1",
        decision: { action: "declined", at: "" },
      },
      "declined",
    ],
  ] as const)("%j reads as %s", (item, status) => {
    expect(experimentStatus(item)).toBe(status);
  });

  it("is no failure while a result is offered", () => {
    expect(
      experimentFailure({ state: "cancelled", chosen: "agg1" }),
    ).toBeNull();
  });
});

describe("results", () => {
  it("reads labels", () => {
    expect(runOfLabel("base2")).toEqual({ kind: "plain", index: 2 });
    expect(runOfLabel("c1")).toEqual({ kind: "final", index: 1 });
    expect(runOfLabel("other")).toBeNull();
  });

  it("counts files or an answer as a result", () => {
    expect(leftResult(rollout("base1", { final_text: "  " }))).toBe(false);
    expect(
      leftResult(rollout("base1", { final_text: "", changed: ["a"] })),
    ).toBe(true);
  });

  it("sets the offered run beside the best plain run and lists the others", () => {
    expect(
      resultLabels({
        result: {
          chosen: "agg2",
          rollouts: rolloutsOf(
            rollout("base1", { status: "timeout" }),
            rollout("base2"),
            rollout("inv1"),
            rollout("dom1", { final_text: "" }),
            rollout("agg1"),
            rollout("agg2"),
          ),
        },
      }),
    ).toEqual({
      offered: "agg2",
      plain: "base2",
      others: ["agg1", "base1", "inv1"],
    });
    expect(resultLabels({})).toEqual({
      offered: null,
      plain: null,
      others: [],
    });
  });
});

describe("lastUserRequest", () => {
  it("takes the last visible human text", () => {
    const messages = [
      { type: "human", content: "First" },
      { type: "human", content: "Second" },
      {
        type: "human",
        content: "hidden",
        additional_kwargs: { hide_from_ui: true },
      },
      { type: "ai", content: "Answer" },
    ] as Message[];
    expect(lastUserRequest(messages)).toBe("Second");
    expect(lastUserRequest([])).toBe("");
  });
});
