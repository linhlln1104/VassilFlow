export type AgentOrigin = "builtin" | "personal" | "team";
export type AgentLaunchKind = "chat" | "project";
export type AgentAvailability = "available" | "degraded" | "unavailable";
export type AgentReadinessStatus = "ready" | "degraded" | "unavailable";
export type AgentCategory =
  | "general"
  | "create"
  | "research"
  | "build"
  | "analyze"
  | "automate"
  | "custom";
export type AgentDataAccess =
  | "thread_uploads"
  | "thread_workspace"
  | "thread_outputs";

export interface AgentLaunchMetadata {
  kind: AgentLaunchKind;
  path: string;
  project_kind: string | null;
}

export interface AgentManagementMetadata {
  can_edit: boolean;
  can_delete: boolean;
}

export interface AgentReadinessMetadata {
  key: string;
  status: AgentReadinessStatus;
  required: boolean;
  detail: string;
  metadata: Record<string, string>;
}

export interface AgentProductMetadata {
  id: string;
  display_name: string;
  origin: AgentOrigin;
  category: AgentCategory;
  icon: string;
  status: AgentAvailability;
  required_tools: string[];
  missing_requirements: string[];
  degraded_requirements: string[];
  readiness: AgentReadinessMetadata[];
  data_access: AgentDataAccess[];
  starter_prompts: string[];
  chat_extension: string | null;
  launch: AgentLaunchMetadata;
  management: AgentManagementMetadata;
}

export interface AgentModelSettings {
  temperature?: number | null;
  max_tokens?: number | null;
}

export type ReasoningEffort = "low" | "medium" | "high";

export interface Agent {
  name: string;
  description: string;
  model: string | null;
  tool_groups: string[] | null;
  skills: string[] | null;
  model_settings?: AgentModelSettings | null;
  thinking_enabled?: boolean | null;
  reasoning_effort?: ReasoningEffort | null;
  soul?: string | null;
  product: AgentProductMetadata;
}

export interface AgentCatalog {
  agents: Agent[];
  custom_agent_management_enabled: boolean;
}

export interface CreateAgentRequest {
  name: string;
  description?: string;
  model?: string | null;
  tool_groups?: string[] | null;
  skills?: string[] | null;
  model_settings?: AgentModelSettings | null;
  thinking_enabled?: boolean | null;
  reasoning_effort?: ReasoningEffort | null;
  soul?: string;
}

export interface UpdateAgentRequest {
  description?: string | null;
  model?: string | null;
  tool_groups?: string[] | null;
  skills?: string[] | null;
  model_settings?: AgentModelSettings | null;
  thinking_enabled?: boolean | null;
  reasoning_effort?: ReasoningEffort | null;
  soul?: string | null;
}
