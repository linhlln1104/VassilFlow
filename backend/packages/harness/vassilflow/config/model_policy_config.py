"""Which configured models a deployment may call, and how a run picks one."""

from typing import Literal

from pydantic import BaseModel, Field

DataPolicy = Literal["any", "local_only"]
ModelStrategy = Literal["manual", "auto", "economy", "balanced", "performance", "local_only", "custom"]


class ModelRoutingConfig(BaseModel):
    """Let a run pick its model by strategy instead of by name.

    Off by default, so a run keeps using the model it names or the first one.
    """

    enabled: bool = Field(default=False, description="Offer the strategies in the model picker and accept context.model_strategy on a run.")
    strategy: ModelStrategy = Field(
        default="manual",
        description="Strategy for a run that names neither a model nor a strategy. 'manual' keeps the agent's model or the first model.",
    )
    balanced_min_quality: int = Field(default=3, ge=1, le=5, description="'balanced' takes the cheapest model whose routing.quality is at least this.")
    custom_order: list[str] = Field(default_factory=list, max_length=50, description="Model names for the 'custom' strategy: the first one the run may use wins.")


class ModelPolicyConfig(BaseModel):
    """Restrict model calls by where the model runs.

    ``local_only`` allows only models whose ``locality`` is ``local``. It is
    enforced where every chat model is built, so it covers the lead agent,
    subagents, provider fallbacks, summaries, titles, memory and other
    background calls. A model without a declared locality is treated as remote.
    """

    routing: ModelRoutingConfig = Field(default_factory=ModelRoutingConfig)

    data_policy: DataPolicy = Field(
        default="any",
        description="'any' keeps today's behavior. 'local_only' refuses to build any model whose locality is not 'local', skips such provider fallbacks, and disables a memory backend's own model unless it is declared local.",
    )
