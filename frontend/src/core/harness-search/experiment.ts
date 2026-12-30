import { foldText } from "@/core/agents/naming";

import type {
  ExperimentMode,
  ExperimentProfile,
  ExperimentRecord,
  ExperimentRunContext,
  ExperimentState,
  ExperimentSummary,
  ProductState,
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

export type ExperimentSettings = {
  profile: ExperimentProfile;
  mode: ExperimentMode;
  k: number;
};

/** The two choices of the start dialog; everything else is under its advanced settings. */
export const LEVELS = {
  quick: { profile: "optimized", mode: "focused", k: 1 },
  thorough: { profile: "optimized", mode: "focused", k: 2 },
} as const satisfies Record<string, ExperimentSettings>;
export type Level = keyof typeof LEVELS;

export function levelOf(settings: ExperimentSettings): Level | null {
  const names = Object.keys(LEVELS) as Level[];
  return (
    names.find(
      (name) =>
        LEVELS[name].profile === settings.profile &&
        LEVELS[name].mode === settings.mode &&
        LEVELS[name].k === settings.k,
    ) ?? null
  );
}

/** What the start dialog starts from. Without a conversation it offers a list. */
export interface StartSource {
  threadId: string;
  projectId: string | null;
  task: string;
  k?: number;
  mode?: ExperimentMode;
  profile?: ExperimentProfile | null;
  editorModel?: string | null;
}

/** The same request again, from the conversation's files as they are now. */
export function startSourceOf(
  item: Pick<
    ExperimentSummary,
    | "source_thread_id"
    | "project_id"
    | "task"
    | "k"
    | "mode"
    | "profile"
    | "editor_model"
  >,
): StartSource {
  return {
    threadId: item.source_thread_id,
    projectId: item.project_id,
    task: item.task,
    k: item.k,
    mode: item.mode,
    profile: item.profile,
    editorModel: item.editor_model,
  };
}

/** The title of the conversation an experiment comes from. */
export function sourceName(
  item: Pick<ExperimentSummary, "source_title">,
  untitled: string,
): string {
  return item.source_title?.trim() ? item.source_title : untitled;
}

const MAX_SHORT_TASK = 90;

/** The first sentence of a request, as a title. */
export function shortTask(task: string): string {
  const text = task.trim();
  const first =
    /^[\s\S]*?(?=[.!?:;](?:\s|$)|\n|$)/.exec(text)?.[0].trim() ?? "";
  // A list number or an abbreviation is no title.
  const title = first.length < 8 ? text.replace(/\s+/g, " ") : first;
  if (title.length <= MAX_SHORT_TASK) return title;
  const cut = title.slice(0, MAX_SHORT_TASK);
  return `${cut.slice(0, Math.max(cut.lastIndexOf(" "), 40))}…`;
}

/** What an experiment of size `k` costs at most, in runs of the request and sessions. */
export function experimentCost(
  k: number,
  mode: ExperimentMode = "parallel",
  profile: ExperimentProfile = "reference",
) {
  if (mode === "focused") {
    return { runs: 2 * k + 1, editing: k, picking: 1, closing: 1 };
  }
  return {
    /** k as it is, 2k with one improvement each, k with the combined ones. */
    runs: 4 * k,
    /** Sessions that write improved instructions. */
    editing: 3 * k,
    /** A single final is delivered without a session that picks it. */
    picking: k > 1 || profile === "optimized" ? 1 : 0,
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
  const match = /^(base|inv|dom|agg|c|fix)(\d+)$/.exec(label);
  if (!match) return null;
  const kinds: Record<string, RunKind> = {
    base: "plain",
    inv: "habits",
    dom: "subject",
    agg: "final",
    c: "final",
    fix: "final",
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
function stepsOf(
  k: number,
  mode: ExperimentMode,
  profile: ExperimentProfile,
): Step[] {
  const numbers = Array.from({ length: k }, (_, index) => index + 1);
  const learn: Step = {
    phase: "learn",
    source: "reflection",
    labels: ["learn"],
  };
  const choose: Step = {
    phase: "choose",
    source: "selection",
    labels: ["select"],
  };
  if (mode === "focused") {
    return [
      {
        phase: "plain",
        source: "rollouts",
        labels: [...numbers, k + 1].map((n) => `base${n}`),
      },
      ...numbers.flatMap((n): Step[] => [
        { phase: "combine", source: "stages", labels: [`fix${n}`] },
        { phase: "final", source: "rollouts", labels: [`fix${n}`] },
      ]),
      choose,
      learn,
    ];
  }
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
  if (k > 1 || profile === "optimized") steps.push(choose);
  steps.push(learn);
  return steps;
}

/** How many runs and sessions an experiment takes in all. */
export function stepCount(
  item: Pick<ExperimentSummary, "k" | "mode" | "profile">,
): number {
  return stepsOf(item.k, item.mode, item.profile ?? "reference").reduce(
    (sum, step) => sum + step.labels.length,
    0,
  );
}

export interface PhaseProgress {
  phase: Phase;
  done: number;
  total: number;
  current: boolean;
}

export function experimentProgress(
  record: Pick<ExperimentRecord, "k" | "mode" | "profile" | "state" | "result">,
): { done: number; total: number; phases: PhaseProgress[] } {
  const result = record.result ?? {};
  const doneOf = (step: Step): number => {
    if (step.source === "selection") return result.selection ? 1 : 0;
    if (step.source === "reflection") return result.reflection ? 1 : 0;
    const finished = result[step.source] ?? {};
    return step.labels.filter((label) => Object.hasOwn(finished, label)).length;
  };
  const steps = stepsOf(
    record.k,
    record.mode,
    record.profile ?? "reference",
  ).map((step) => ({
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
    candidates: result?.candidates ?? [],
    total_tokens: result?.cost?.total.total_tokens ?? null,
  };
}

export type ExperimentFailure =
  | "no_result"
  | "selection_failed"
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
    case "selection_failed":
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

export const EXPERIMENT_GROUPS = ["waiting", "active", "done"] as const;
export type ExperimentGroup = (typeof EXPERIMENT_GROUPS)[number];

/** Where the list shows an experiment: what the user has to decide comes first. */
export function groupOfExperiment(item: ExperimentSummary): ExperimentGroup {
  const choice =
    item.chosen ??
    (item.outcome === "selection_failed" && item.candidates?.length);
  // A deleted conversation cannot take a result any more.
  if (choice && !item.decision && item.source_title !== null) return "waiting";
  return isExperimentActive(item) ? "active" : "done";
}

/** Matches every word in the request or the conversation's title. */
export function filterExperiments(
  items: readonly ExperimentSummary[],
  query: string,
): ExperimentSummary[] {
  const words = foldText(query).split(/\s+/).filter(Boolean);
  return items.filter((item) => {
    const text = foldText(`${item.task} ${item.source_title ?? ""}`);
    return words.every((word) => text.includes(word));
  });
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
 * What the host found in a run's result. A record from before those checks says
 * only how the run ended.
 */
export function productOf(
  rollout: Pick<Rollout, "changed" | "final_text" | "product" | "status">,
): ProductState {
  if (rollout.product) return rollout.product;
  if (!leftResult(rollout)) return "none";
  return rollout.status === "success" ? "valid" : "partial";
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
    usable.find((label) => productOf(rollouts[label]!) === "valid") ??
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

/** The paths of a text field, one per line or separated by commas. */
export function pathList(text: string): string[] {
  return [
    ...new Set(
      text
        .split(/[\n,]/)
        .map((path) => path.trim())
        .filter(Boolean),
    ),
  ];
}

/** Pages, pictures and tables say more at a glance than source files, so they come first. */
export function previewableFirst(paths: readonly string[]): string[] {
  const rank = (path: string) =>
    /\.(html?|pdf|png|jpe?g|gif|webp|svg)$/i.test(path)
      ? 0
      : /\.(md|csv|tsv|docx?|xlsx?|pptx?)$/i.test(path)
        ? 1
        : 2;
  return [...paths].sort((a, b) => rank(a) - rank(b));
}

/** Where a changed file lies in the sandbox of the run's own thread. */
export function sandboxPath(path: string): string {
  return `/mnt/user-data/${path}`;
}
