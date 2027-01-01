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

/**
 * What a `blocked` item waits for. `approval`: an agent proposed it and
 * nothing has run. `acceptance`: the result is ready. `user`: a question, an
 * error or a failed review, told in `blocked_reason`; `subtask` is the same in
 * one of its subtasks.
 */
export type WorkWaitingOn =
  | "approval"
  | "acceptance"
  | "user"
  | "subtask"
  /** Needs nobody: it starts when the items it builds on are accepted. */
  | "items";

/** An item whose result another one builds on. `gone`: its files never come. */
export interface WorkBase {
  id: string;
  key: string;
  title: string;
  state: "open" | "ready" | "gone" | (string & {});
}

export type WorkHistoryKind =
  | "started"
  | "work"
  | "review"
  | "checks"
  | "done"
  | "blocked"
  | "planned"
  | "plan_rejected"
  | "replanned"
  | "needs_user"
  | "continued"
  | "taken"
  | "replaced"
  | "merged"
  | "merge_conflict"
  | "combined_review"
  /** The one round for rare faults; on a team item with the `keys` of its parts. */
  | "tidy"
  | "stopped"
  | "interrupted"
  | "proposed"
  | "approved"
  | "ready"
  | "accepted"
  | "declined"
  | "feedback"
  /** Approved or started, but other items have to be accepted first. */
  | "waits"
  /** On the item that goes on with another, and on that other one. */
  | "follows"
  | "followed";

export type WorkPointKind =
  /** Breaks something the owner asked for; `proof` quotes the owner. */
  | "request"
  /** Fails or loses data in normal use; `proof` says how to see it. */
  | "broken"
  /** Does not fit how another part calls it. */
  | "contract"
  /** Needs a change in files this part may not touch. */
  | "elsewhere"
  /** A fault that needs a coincidence; fixed in one round at the end. */
  | "later"
  /** Shows only after a step nobody spoke of; for the owner to pick from. */
  | "extra"
  /** Never sends work back; kept for the owner. */
  | "note";

/** One thing a reviewer raised. Every text can be empty. */
export interface WorkPoint {
  kind: WorkPointKind | (string & {});
  file: string;
  problem: string;
  proof: string;
  fix: string;
  /** What has to be done before an `extra` fault shows. */
  when?: string;
}

/** A point of a finished result; `key` names the part or item it belongs to. */
export interface WorkResultPoint extends WorkPoint {
  key: string;
}

/** A point that a finished item leaves undone. */
export interface WorkLeftPoint extends WorkResultPoint {
  /** The same for the same words, so a click means the point that was shown. */
  id: string;
  /** What was broken before the work too has this kind and no other. */
  kind: WorkPointKind | "before" | (string & {});
  /** The open item that took it over; null when nobody did. */
  given_to: string | null;
}

/** An item that goes on with a finished one. */
export interface WorkFollower {
  id: string;
  key: string;
  title: string;
  status: WorkItemStatus | null;
}

export type WorkCheckState = "passed" | "failed" | "not_run";

/** One run of the project's tests; `why` tells why there was none. */
export interface WorkTestRun {
  state: WorkCheckState;
  why:
    | "no_project"
    | "off"
    | "no_tests"
    | "unavailable"
    | "timeout"
    | "too_big"
    | "missing_library"
    | "outside"
    | "before"
    | (string & {});
  /** For `missing_library`: its name. */
  detail: string;
  folder: string;
  passed: number;
  failed: number;
  /** Failed before this work too. */
  oldFailures: string[];
  /** Passed before this work, and are gone or skipped now. */
  removed: string[];
  skipped: string[];
  /** Fail because of this work. */
  failedTests: string[];
  /** Failed once and passed once on the same files. */
  unstable: string[];
  /** Modules that neither the project nor the environment has. */
  missing: string[];
  /** Need the internet or another service. */
  offline: string[];
  /** Fail now, and nobody knows whether they did before. */
  unclear: string[];
}

export interface WorkPageError {
  page: string;
  text: string;
}

/** The project's pages, opened once each. */
export interface WorkPageRun {
  state: WorkCheckState;
  why:
    | "no_entry"
    | "no_start"
    | "outside"
    | "missing_library"
    | "unavailable"
    | "off"
    | "timeout"
    | "too_big"
    | "no_tables"
    | "before"
    | (string & {});
  /** Why the program did not start, or the library that is missing. */
  detail: string;
  opened: string[];
  problems: WorkPageError[];
  /** The environment may be the reason. */
  unsure: WorkPageError[];
  /** Broken before this work too. */
  old: WorkPageError[];
}

/** What the server found when it ran the result; read it with `readChecks`. */
export interface WorkChecks {
  tests: WorkTestRun;
  /** Null when the work has no pages. */
  pages: WorkPageRun | null;
}

interface OpenPoints {
  /** How many earlier points are solved. */
  fixed: number;
  /** The points that still hold the part up. */
  points: WorkPoint[];
}

/** Why an item stopped, for the interface to tell in the user's language. */
export type WorkStop =
  | ({ code: "same_point" } & OpenPoints)
  | ({ code: "rounds" } & OpenPoints)
  | ({ code: "elsewhere" } & OpenPoints)
  | { code: "asks"; agent: string; question: string }
  | { code: "asks_in_thread"; agent: string }
  | {
      code: "run_failed";
      who: "worker" | "reviewer" | "lead";
      cause: "timeout" | "budget" | "cancelled" | "error";
      model: string;
      error: string;
    }
  | { code: "checks"; files: { path: string; error: string }[] }
  | { code: "no_verdict"; agent: string }
  | { code: "clash"; files: string[] }
  | { code: "approval_open" }
  | { code: "lead_asks"; question: string; key: string }
  | { code: "plan_rejected"; error: string }
  | { code: "subtasks"; keys: string[] }
  /** The items it was to go on from were dropped, deleted or closed by hand. */
  | { code: "base_gone"; keys: string[] }
  /** Not from the board: the Gateway restarted while the item ran. */
  | { code: "interrupted" };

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
  /** The parts that a round for rare faults opened again. */
  keys?: unknown;
  reply?: string | null;
  /** On `ready` and `accepted`: which of the files no longer exist. */
  deleted?: unknown;
  /** On `accepted`: the item needed no acceptance, so nobody clicked. */
  by_itself?: boolean;
  /** Of a `waits` entry: the items it waits for. */
  items?: { id: string; key: string }[];
  /** On `ready`: what the reviewer still asked for when the rounds were used up. */
  objection?: string | null;
  /** On `ready`: the same as points, instead of the `objection` text. */
  objection_points?: unknown;
  /** On an older `ready`: nobody could run code, so the result was only read. */
  not_run?: unknown;
  /** On `checks`, `ready` and `done`: the server's own run of the result. */
  checks?: unknown;
  /** On `checks`: the owner asked for this run. On `replanned`: their words did. */
  by_owner?: boolean;
  /** On `feedback`: written in the chat while the item could still take it in. */
  live?: boolean;
  /** On `feedback` of a part: the lead passed on what the user's words change for it. */
  by_lead?: boolean;
  /** On `feedback`: the user's words alone, when `notes` adds to them. */
  said?: string;
  /** On plans and `work`: how many `feedback` entries their prompt had. */
  heard?: number;
  /** What a review or a run raised, or what `ready` and `taken` leave open. */
  points?: unknown;
  /** On `blocked`: the structured form of `reason`; read it with `readStop`. */
  stop?: unknown;
  reason?: string | null;
  /** On `replanned`: the open parts that stay, and those the lead dropped. */
  kept?: unknown;
  dropped?: unknown;
  /** On `continued`: the new parts that run first, and the agent before. */
  before?: unknown;
  from?: unknown;
  resume?: boolean;
  key?: string;
  files?: unknown;
  /** `accepted`: the files were copied into the chat the item came from. */
  delivered?: boolean;
  /** `accepted`: files saved next to the user's own version of them. */
  aside?: unknown;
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
  /** On a subtask: IDs of the siblings it waits for; null when it waits for every earlier one. */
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
  /** A `WorkWaitingOn` while the item is blocked; read it with `waitOf`. */
  waiting_on: string | null;
  blocked_reason: string | null;
  /** The result waits for the user before it counts as done. */
  acceptance: boolean;
  /**
   * The model for agents of this item that have none of their own. Null on a
   * subtask means the parent's, elsewhere the default model.
   */
  model_name: string | null;
  /** The model the assignee will run on; only the item detail names it. */
  assignee_model?: string | null;
  active?: unknown;
  review_round?: number | null;
  history: WorkHistoryEntry[] | null;
  /** On a blocked subtask: the user may take it as it is. */
  can_take?: boolean;
  /** Null for subtasks: only a top-level item owns a running task. */
  running: boolean | null;
  /**
   * What a finished item leaves; read it with `leftPoints`. A server that
   * sends no list cannot open an item that goes on with another.
   */
  left?: unknown;
  /** The items whose results this one builds on. */
  waits_for?: WorkBase[];
  /** The item this one goes on with; its `id` is null once it was deleted. */
  follows?: { id: string | null; key: string } | null;
  /** The items that go on with this one, without dropped and deleted ones. */
  followed_by?: WorkFollower[];
  /** Whether a follow-up starts from the chat's files, and not from the session's. */
  files_in_chat?: boolean;
  /** Present when the item was read, not in the answer to a change. */
  usage?: WorkUsage;
  created_at: string;
  updated_at: string;
}

export interface WorkItemDetail extends WorkItem {
  subtasks: WorkItem[];
  /** Unfinished items of the same chat that this one could wait for. */
  could_wait_for?: Omit<WorkBase, "state">[];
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
  acceptance?: boolean;
  model_name?: string | null;
  /** The finished item whose files this one starts from, and the picked points. */
  follows?: { item_id: string; points: string[] };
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
  acceptance?: boolean;
  model_name?: string | null;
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
  /** Its last three finished runs all failed; absent from an older server. */
  failing?: boolean;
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
  /** The same as the reason in fields, when the board knows it. */
  stop?: Record<string, unknown> | null;
  waiting_on?: string | null;
  thread_id?: string | null;
  /** Of a chat: the run that ended on the question. */
  run_id?: string | null;
  /** The chat a work item came from. */
  source_thread_id?: string | null;
  project_id?: string | null;
  updated_at: string | null;
}

export interface WorkInbox {
  entries: InboxEntry[];
}
