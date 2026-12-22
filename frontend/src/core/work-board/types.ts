export type WorkItemStatus =
  | "backlog"
  | "todo"
  | "in_progress"
  | "in_review"
  | "blocked"
  | "done"
  | "cancelled";

/** Columns a person may move a card into; the board service owns the rest. */
export type ManualWorkItemStatus = "backlog" | "todo" | "done" | "cancelled";

export type WorkItemPriority = "urgent" | "high" | "medium" | "low";

export type WorkAssigneeKind = "agent" | "team" | "user";

export type WorkHistoryKind =
  | "started"
  | "work"
  | "review"
  | "done"
  | "blocked"
  | "planned"
  | "plan_rejected"
  | "replanned"
  | "needs_user"
  | "replaced"
  | "merged"
  | "merge_conflict"
  | "combined_review"
  | "stopped"
  | "interrupted";

/**
 * One step of an item's history. The board writes several shapes; every field
 * other than `at` and `kind` is optional and is read defensively.
 */
export interface WorkHistoryEntry {
  at: string;
  kind: WorkHistoryKind | (string & {});
  round?: number;
  agent?: string;
  thread_id?: string | null;
  run_id?: string | null;
  status?: string | null;
  stop_reason?: string | null;
  verdict?: string | null;
  decision?: string | null;
  notes?: string | null;
  changed?: unknown;
  /** Tools the step called that needed an approval nobody could give. */
  refused_tools?: unknown;
  reply?: string | null;
  reason?: string | null;
  resume?: boolean;
  key?: string;
  files?: unknown;
  subtasks?: unknown;
  error?: string | null;
  attempt?: number;
  phase?: string | null;
  question?: string | null;
  /** The run's model and tokens; only the item detail adds them. */
  model?: string | null;
  total_tokens?: number;
}

export interface WorkModelUsage {
  /** Null when the run row names no model. */
  model: string | null;
  runs: number;
  total_tokens: number;
}

/** Every run in the item's threads; a parent includes its subtasks. */
export interface WorkUsage {
  runs: number;
  total_tokens: number;
  models: WorkModelUsage[];
}

export interface WorkItem {
  id: string;
  number: number;
  key: string;
  title: string;
  description: string;
  project_id: string | null;
  parent_id: string | null;
  /** IDs of the sibling subtasks this one waits for; null when it waits for every earlier one. */
  depends_on?: string[] | null;
  status: WorkItemStatus;
  priority: WorkItemPriority;
  position: number;
  assignee_kind: WorkAssigneeKind | null;
  assignee: string | null;
  reviewer_agent: string | null;
  source_thread_id: string | null;
  home_thread_id: string | null;
  phase: string | null;
  waiting_on: string | null;
  blocked_reason: string | null;
  active?: unknown;
  review_round?: number | null;
  history: WorkHistoryEntry[] | null;
  /** Null for subtasks: only a top-level item owns a running task. */
  running: boolean | null;
  /** Present when the item was read, not in the answer to a change. */
  usage?: WorkUsage;
  created_at: string;
  updated_at: string;
}

export interface WorkItemDetail extends WorkItem {
  subtasks: WorkItem[];
}

export interface WorkItemList {
  items: WorkItem[];
  agents_working: number;
}

export interface WorkItemCreatePayload {
  title: string;
  description?: string;
  project_id?: string | null;
  status?: "backlog" | "todo";
  priority?: WorkItemPriority;
  assignee_kind?: WorkAssigneeKind | null;
  assignee?: string | null;
  reviewer_agent?: string | null;
  source_thread_id?: string | null;
}

export interface WorkItemUpdatePayload {
  title?: string;
  description?: string;
  status?: ManualWorkItemStatus;
  priority?: WorkItemPriority;
  position?: number;
  assignee_kind?: WorkAssigneeKind | null;
  assignee?: string | null;
  reviewer_agent?: string | null;
  source_thread_id?: string | null;
  project_id?: string | null;
}

export interface AgentTeamMember {
  agent: string;
  role: string;
}

export interface AgentTeam {
  id: string;
  name: string;
  description: string;
  lead_agent: string;
  reviewer_agent: string | null;
  members: AgentTeamMember[];
  created_at: string;
  updated_at: string;
}

export interface AgentTeamPayload {
  name: string;
  description?: string;
  lead_agent: string;
  reviewer_agent?: string | null;
  members: AgentTeamMember[];
}

export interface RosterCurrentItem {
  id: string;
  key: string;
  title: string;
  status: WorkItemStatus;
  phase: string | null;
}

export interface RosterTeamRole {
  team_id: string;
  team: string;
  role: string;
}

export interface RosterAgent {
  name: string;
  display_name: string;
  description: string;
  model: string | null;
  state: "working" | "idle";
  current_items: RosterCurrentItem[];
  teams: RosterTeamRole[];
  runs: number;
  active: number;
  failed: number;
  last_run_at: string | null;
  total_tokens: number;
}

export interface AgentRoster {
  agents: RosterAgent[];
  default_agent?: unknown;
}

export type InboxEntryKind = "work_item" | "thread" | "harness_result";

export interface InboxEntry {
  kind: InboxEntryKind;
  id: string;
  key?: string;
  title: string;
  reason: string | null;
  waiting_on?: string | null;
  thread_id?: string | null;
  project_id?: string | null;
  updated_at: string | null;
}

export interface WorkInbox {
  entries: InboxEntry[];
}
