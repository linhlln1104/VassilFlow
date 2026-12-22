import type {
  ExperimentMode,
  ExperimentRecord,
  ExperimentRunContext,
  ExperimentState,
  ExperimentSummary,
  Rollout,
} from "./types";

export const HARNESS_SEARCH_POLL_MS = 4000;

export const IMPROVE_PATH = "/workspace/improve";

export function pathOfExperiment(experimentId: string): string {
  return `${IMPROVE_PATH}/${encodeURIComponent(experimentId)}`;
}

export function isExperimentActive(
  item: { state: ExperimentState } | null | undefined,
): boolean {
  return item?.state === "queued" || item?.state === "running";
}

/** Polling runs while an experiment is queued or running, and stops then. */
export function experimentsRefetchInterval(
  items: readonly { state: ExperimentState }[] | undefined,
): number | false {
  return (items ?? []).some(isExperimentActive)
    ? HARNESS_SEARCH_POLL_MS
    : false;
}

/** What an experiment of size `k` costs, in runs of the request and sessions. */
export function experimentCost(k: number) {
  return {
    /** k as it is, 2k with one improvement each, k with the combined ones. */
    runs: 4 * k,
    /** Sessions that write improved instructions. */
    editing: 3 * k,
    /** A single final is delivered without a session that picks it. */
    picking: k > 1 ? 1 : 0,
    closing: 1,
  };
}

const RUN_CONTEXT_KEYS = [
  "model_name",
  "thinking_enabled",
  "reasoning_effort",
  "is_plan_mode",
  "subagent_enabled",
  "mode_default_fields",
] as const satisfies readonly (keyof ExperimentRunContext)[];

/**
 * The run settings of a chat that an experiment accepts. The server refuses
 * any other key, so the chat's full run context is filtered here.
 */
export function experimentRunContext(
  runContext: Record<string, unknown>,
): ExperimentRunContext {
  return Object.fromEntries(
    RUN_CONTEXT_KEYS.filter(
      (key) => runContext[key] !== undefined && runContext[key] !== null,
    ).map((key) => [key, runContext[key]]),
  );
}

export type RunKind = "plain" | "habits" | "subject" | "final";

/** What a run label such as `inv2` stands for, and its number. */
export function runOfLabel(
  label: string,
): { kind: RunKind; index: number } | null {
  const match = /^(base|inv|dom|agg|c)(\d+)$/.exec(label);
  if (!match) return null;
  const kinds: Record<string, RunKind> = {
    base: "plain",
    inv: "habits",
    dom: "subject",
    agg: "final",
    c: "final",
  };
  return { kind: kinds[match[1]!]!, index: Number(match[2]) };
}

export const PHASES = [
  "plain",
  "edit",
  "try",
  "combine",
  "final",
  "choose",
  "learn",
] as const;
export type Phase = (typeof PHASES)[number];

type Step = {
  phase: Phase;
  source: "rollouts" | "stages" | "selection" | "reflection";
  labels: string[];
};

/** The steps of an experiment in the order the host takes them. */
function stepsOf(k: number, mode: ExperimentMode): Step[] {
  const numbers = Array.from({ length: k }, (_, index) => index + 1);
  const rounds = mode === "sequential" ? numbers.map((n) => [n]) : [numbers];
  const final = mode === "sequential" ? "c" : "agg";
  const steps: Step[] = [
    {
      phase: "plain",
      source: "rollouts",
      labels: numbers.map((n) => `base${n}`),
    },
  ];
  for (const round of rounds) {
    const candidates = round.flatMap((n) => [`inv${n}`, `dom${n}`]);
    const finals = round.map((n) => `${final}${n}`);
    steps.push(
      { phase: "edit", source: "stages", labels: candidates },
      { phase: "try", source: "rollouts", labels: candidates },
      { phase: "combine", source: "stages", labels: finals },
      { phase: "final", source: "rollouts", labels: finals },
    );
  }
  if (k > 1) {
    steps.push({ phase: "choose", source: "selection", labels: ["select"] });
  }
  steps.push({ phase: "learn", source: "reflection", labels: ["learn"] });
  return steps;
}

export interface PhaseProgress {
  phase: Phase;
  done: number;
  total: number;
  current: boolean;
}

export function experimentProgress(
  record: Pick<ExperimentRecord, "k" | "mode" | "state" | "result">,
): { done: number; total: number; phases: PhaseProgress[] } {
  const result = record.result ?? {};
  const doneOf = (step: Step): number => {
    if (step.source === "selection") return result.selection ? 1 : 0;
    if (step.source === "reflection") return result.reflection ? 1 : 0;
    const finished = result[step.source] ?? {};
    return step.labels.filter((label) => Object.hasOwn(finished, label)).length;
  };
  const steps = stepsOf(record.k, record.mode).map((step) => ({
    phase: step.phase,
    done: doneOf(step),
    total: step.labels.length,
  }));
  const current = isExperimentActive(record)
    ? steps.find((step) => step.done < step.total)?.phase
    : undefined;
  const phases = PHASES.flatMap((phase) => {
    const own = steps.filter((step) => step.phase === phase);
    if (own.length === 0) return [];
    return [
      {
        phase,
        done: own.reduce((sum, step) => sum + step.done, 0),
        total: own.reduce((sum, step) => sum + step.total, 0),
        current: phase === current,
      },
    ];
  });
  return {
    done: phases.reduce((sum, phase) => sum + phase.done, 0),
    total: phases.reduce((sum, phase) => sum + phase.total, 0),
    phases,
  };
}

/** The list's view of a full record, which keeps three of its fields in `result`. */
export function summaryOf(record: ExperimentRecord): ExperimentSummary {
  const { result, ...stored } = record;
  return {
    ...stored,
    step: result?.step ?? null,
    outcome: result?.outcome ?? null,
    chosen: result?.chosen ?? null,
  };
}

export type ExperimentFailure =
  | "no_result"
  | "budget_exhausted"
  | "base_failed"
  | "interrupted"
  | "cancelled"
  | "failed";

export type ExperimentStatus =
  | ExperimentFailure
  | "accepted"
  | "declined"
  | "ready"
  | "queued"
  | "running";

/** Why an experiment that is over offers nothing; null when it runs or offers a result. */
export function experimentFailure(
  item: Pick<ExperimentSummary, "state" | "outcome" | "chosen">,
): ExperimentFailure | null {
  if (item.chosen || isExperimentActive(item)) return null;
  if (item.state === "interrupted" || item.state === "cancelled") {
    return item.state;
  }
  switch (item.outcome) {
    case "no_result":
    case "budget_exhausted":
    case "base_failed":
      return item.outcome;
    default:
      return "failed";
  }
}

/**
 * What the user needs to know first: their own decision, then a result that
 * waits for one (which can come before the experiment ends), then the state.
 */
export function experimentStatus(
  item: Pick<ExperimentSummary, "state" | "outcome" | "chosen" | "decision">,
): ExperimentStatus {
  if (item.decision) return item.decision.action;
  if (item.chosen) return "ready";
  return (
    experimentFailure(item) ?? (item.state === "queued" ? "queued" : "running")
  );
}

/** Whether a run left something that can go into the conversation. */
export function leftResult(
  rollout: Pick<Rollout, "changed" | "final_text"> | null | undefined,
): boolean {
  return Boolean(
    rollout && (rollout.changed.length > 0 || rollout.final_text.trim()),
  );
}

/**
 * The runs to show: the offered one, the best run of the unmodified agent, and
 * every other run that left a result.
 */
export function resultLabels(record: Pick<ExperimentRecord, "result">): {
  offered: string | null;
  plain: string | null;
  others: string[];
} {
  const rollouts = record.result?.rollouts ?? {};
  const labels = Object.keys(rollouts);
  const chosen = record.result?.chosen;
  const offered = chosen && Object.hasOwn(rollouts, chosen) ? chosen : null;
  const plainRuns = labels
    .filter((label) => runOfLabel(label)?.kind === "plain")
    .sort((a, b) => a.localeCompare(b));
  const usable = plainRuns.filter((label) => leftResult(rollouts[label]));
  const plain =
    usable.find((label) => rollouts[label]!.status === "success") ??
    usable[0] ??
    plainRuns[0] ??
    null;
  const order: Record<RunKind, number> = {
    final: 0,
    plain: 1,
    habits: 2,
    subject: 3,
  };
  const rank = (label: string) => {
    const run = runOfLabel(label);
    return run ? order[run.kind] * 100 + run.index : 1000;
  };
  return {
    offered,
    plain,
    others: labels
      .filter(
        (label) =>
          label !== offered && label !== plain && leftResult(rollouts[label]),
      )
      .sort((a, b) => rank(a) - rank(b)),
  };
}

/** Where a changed file lies in the sandbox of the run's own thread. */
export function sandboxPath(path: string): string {
  return `/mnt/user-data/${path}`;
}
