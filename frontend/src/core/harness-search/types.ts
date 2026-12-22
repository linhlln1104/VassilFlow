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
  | "budget_exhausted"
  | "base_failed";

export type ExperimentMode = "parallel" | "sequential";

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
  final_text: string;
  artifacts: string[];
  error: string;
  seconds: number;
  /** 0 when the host keeps no usage for the run. */
  tokens: number;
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
  method: "trivial" | "selector" | "fallback" | "none";
  why: string;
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
  "step" | "outcome" | "chosen"
> {
  run_context?: ExperimentRunContext | null;
  editor_model?: string | null;
  seed?: { files: number; bytes: number } | null;
  result?: ExperimentResult | null;
}

export interface ExperimentCreatePayload {
  source_thread_id: string;
  task: string;
  k: number;
  mode: ExperimentMode;
  editor_model: string | null;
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
