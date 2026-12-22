/** Token projection of /api/console responses; optional monetary fields are ignored. */
export interface UsageDay {
  date: string;
  total_tokens: number;
  input_tokens: number;
  output_tokens: number;
  runs: number;
  /** Subagent batch items with usage this day; their tokens are in the totals. */
  batch_items?: number;
}

export interface ModelUsage {
  tokens: number;
  runs: number;
  input_tokens: number;
  cache_read_tokens: number;
}

export interface UsageSummary {
  days: UsageDay[];
  by_model: Record<string, ModelUsage>;
  total_tokens: number;
  total_runs: number;
  /** Subagent batch items in the window: not runs, but their tokens count. */
  total_batch_items?: number;
}

/** How the finished runs of one model ended. */
export interface ModelOutcome {
  /** Null when the run rows name no model. */
  model: string | null;
  runs: number;
  /** Runs per verification verdict; a run without one is in none. */
  verdicts: Record<string, number>;
  /** Passed share of the runs that could be checked; null without any. */
  pass_rate: number | null;
  /** Work board reviews of these runs that reached a decision. */
  reviews: number;
  approved: number;
  approval_rate: number | null;
}

export interface UsageRun {
  run_id: string;
  thread_id: string;
  thread_title: string | null;
  assistant_id: string | null;
  status: string;
  model_name: string | null;
  created_at: string | null;
  updated_at: string | null;
  duration_seconds: number | null;
  total_tokens: number;
  message_count: number;
  error: string | null;
}

export interface UsageRunsResponse {
  runs: UsageRun[];
  has_more: boolean;
}

export type UsagePeriod = 7 | 30;
export type UsageRunFilter = "all" | "error" | "timeout";
