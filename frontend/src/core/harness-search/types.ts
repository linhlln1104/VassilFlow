export type ExperimentState =
  | "queued"
  | "running"
  | "succeeded"
  | "failed"
  | "cancelled"
  | "interrupted";

export type ExperimentOutcome =
  | "running"
  | "completed"
  | "no_result"
  | "selection_failed"
  | "budget_exhausted"
  | "base_failed";

export type ExperimentMode = "parallel" | "sequential" | "focused";

/** `reference` follows the published method; `optimized` compares every valid result. */
export type ExperimentProfile = "reference" | "optimized";

/** What the host found in a run's result. `none` is a run that left nothing. */
export type ProductState = "valid" | "partial" | "invalid" | "none";

export interface ProductProblem {
  code: string;
  path?: string;
  detail?: string;
}

export type ExperimentDecision =
  | { action: "accepted"; label: string; files: string[]; at: string }
  | { action: "declined"; at: string };

export interface ExperimentSummary {
  experiment_id: string;
  state: ExperimentState;
  source_thread_id: string;
  project_id: string | null;
  task: string;
  k: number;
  mode: ExperimentMode;
  /** Absent on records from before the two profiles. */
  profile?: ExperimentProfile | null;
  created_at: string | null;
  started_at?: string | null;
  finished_at?: string | null;
  error?: string | null;
  lesson_id?: string | null;
  decision?: ExperimentDecision | null;
  /** The last finished step, such as "rolled base1". */
  step?: string | null;
  outcome?: ExperimentOutcome | null;
  /** Label of the offered final. It can be set while the state is still "running". */
  chosen?: string | null;
  /** Runs with a whole result, offered or not. */
  candidates?: string[];
  /** Null or absent when the host kept no usage. */
  total_tokens?: number | null;
  /** Finished runs and sessions, for the progress of one that runs. */
  steps_done?: number;
  editor_model?: string | null;
  /** Empty for an untitled conversation, null when it was deleted. */
  source_title?: string | null;
}

export interface ExperimentList {
  experiments: ExperimentSummary[];
  /** The server works on an experiment, perhaps another user's, and takes no second one. */
  busy: boolean;
}

/** One run of the request on its own copy of the conversation's files. */
export interface Rollout {
  label: string;
  thread_id: string;
  run_id: string;
  status: string;
  stop_reason: string | null;
  /** The host's `run.verification` payload; read it defensively. */
  verification: unknown;
  /** Paths below `/mnt/user-data`, for example `workspace/a.py`. */
  changed: string[];
  /** Those of `changed` that the run removed. */
  deleted?: string[];
  final_text: string;
  artifacts: string[];
  error: string;
  seconds: number;
  /** 0 when the host keeps no usage for the run. */
  tokens: number;
  /** Absent on records from before the host checked results. */
  product?: ProductState;
  problems?: ProductProblem[];
  /** The host's own checks passed on the final files. */
  verified?: boolean;
  /** The run whose result this is, when an equal harness was not run again. */
  reused?: string | null;
}

export interface RolloutFile {
  path: string;
  status: "added" | "changed" | "deleted";
  bytes: number;
  /** Unified diff; null for a binary or very large file. */
  diff: string | null;
  diff_cut?: boolean;
}

export interface RolloutDetail extends Rollout {
  files: RolloutFile[];
}

/** An editing session and the instructions it wrote. */
export interface ExperimentStage {
  label: string;
  dim: string;
  kept_base: boolean;
  fell_back: boolean;
  error: string;
  attempts: number;
  notes: string;
  seconds: number;
  thread_id: string;
  diff?: unknown;
  /** Instruction files by path. */
  harness: Record<string, string>;
}

export interface ExperimentSelection {
  pool: string[];
  dropped: string[];
  chosen: string | null;
  method: SelectionMethod;
  why: string;
  /** The letters under which a session saw the candidates. */
  id_map?: Record<string, string>;
  /** True only when a session read more than one candidate. */
  compared?: boolean;
}

export type SelectionMethod =
  | "trivial"
  | "only_valid"
  | "selector"
  | "identical"
  | "verified_base"
  | "failed"
  | "none"
  /** Only on older records. */
  | "fallback";

export type CostRole =
  | "executor"
  | "inv"
  | "dom"
  | "compose"
  | "select"
  | "reflect";

export interface CostSum {
  runs: number;
  calls: number;
  failed_calls: number;
  total_tokens: number;
  input_tokens: number;
  output_tokens: number;
  cache_read_tokens: number;
}

export interface ExperimentCost {
  total: CostSum;
  to_result: CostSum;
  roles: Partial<Record<CostRole, CostSum>>;
  fallbacks: {
    label: string;
    role: string;
    attempt: number;
    reason: string;
  }[];
  /** False when some call reported no usage: the totals are a lower bound. */
  complete: boolean;
}

export interface LessonExperience {
  cue?: string;
  lesson?: string;
  evidence?: string;
  confidence?: string;
  edits?: string;
}

export interface ExperimentReflection {
  experience: LessonExperience;
  edits: string;
  error: string;
}

export interface ExperimentLedger {
  R: number;
  expected_R: number;
  P: number;
  expected_P: number;
  seconds: number;
}

export interface ExperimentResult {
  step?: string | null;
  outcome?: ExperimentOutcome | null;
  chosen?: string | null;
  error?: string | null;
  /** False when the offered final ran with the agent's usual instructions. */
  harness_changed?: boolean;
  rollouts?: Record<string, Rollout>;
  stages?: Record<string, ExperimentStage>;
  selection?: ExperimentSelection;
  candidates?: string[];
  cost?: ExperimentCost;
  reflection?: ExperimentReflection;
  ledger?: ExperimentLedger;
}

export interface ExperimentRunContext {
  model_name?: string;
  thinking_enabled?: boolean;
  reasoning_effort?: string;
  is_plan_mode?: boolean;
  subagent_enabled?: boolean;
  mode_default_fields?: string[];
}

/** The full record; `result` is absent before the first step. */
export interface ExperimentRecord extends Omit<
  ExperimentSummary,
  "step" | "outcome" | "chosen" | "candidates" | "total_tokens" | "steps_done"
> {
  run_context?: ExperimentRunContext | null;
  seed?: { files: number; bytes: number } | null;
  result?: ExperimentResult | null;
}

export interface ExperimentCreatePayload {
  source_thread_id: string;
  task: string;
  k: number;
  mode: ExperimentMode;
  profile: ExperimentProfile;
  editor_model: string | null;
  /** Files below `workspace/` or `outputs/` that a result must hold. */
  required_files?: string[];
  limits?: { experiment_tokens: number };
  context: ExperimentRunContext;
}

export interface Lesson {
  lesson_id: string;
  project_id: string | null;
  experiment_id: string;
  task: string;
  label: string;
  why: string;
  harness: Record<string, string>;
  experience: LessonExperience;
  created_at: string;
}
