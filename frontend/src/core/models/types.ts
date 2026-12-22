export type ModelThinkingMode = "unsupported" | "optional" | "required";

export interface ModelReasoningEffortCapabilities {
  /** Accepted effort values in the provider's own vocabulary, in display order. */
  values: string[];
  /** Effort the Gateway applies when the caller does not choose one. */
  default: string | null;
  /** VassilFlow generic value (minimal/low/medium/high) -> provider value. */
  aliases: Record<string, string>;
}

/**
 * Normalized reasoning capability contract projected by `/api/models`
 * (issue #5073). Legacy profiles report `source: "legacy"` with the generic
 * effort vocabulary, which is what the UI used to assume from the booleans.
 */
export interface ModelReasoningCapabilities {
  thinking: ModelThinkingMode;
  effort: ModelReasoningEffortCapabilities | null;
  history: "preserve" | "clear" | null;
  source: "legacy" | "contract";
}

export interface Model {
  provider?: string | null;
  id: string;
  name: string;
  model: string;
  display_name: string;
  description?: string | null;
  /** Configured context capacity; optional so an older Gateway still loads. */
  context_window?: number | null;
  /** Where the operator declares the model runs; a local-only project uses only "local". */
  locality?: "local" | "remote" | "unknown";
  /** @deprecated derived from `reasoning`; kept for older Gateways. */
  supports_thinking?: boolean;
  /** @deprecated derived from `reasoning`; kept for older Gateways. */
  supports_reasoning_effort?: boolean;
  reasoning?: ModelReasoningCapabilities | null;
}

export interface TokenUsageSettings {
  enabled: boolean;
}

export interface ModelsResponse {
  models: Model[];
  token_usage: TokenUsageSettings;
  /** Values of `context.model_strategy`; empty while routing is off. */
  strategies?: string[];
  /** Strategy of a run that names neither a model nor a strategy. */
  default_strategy?: string;
}
