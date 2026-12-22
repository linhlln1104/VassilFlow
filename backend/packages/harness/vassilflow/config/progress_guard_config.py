"""Configuration for the lead agent's progress guard.

The guard watches three failure modes of long runs that the loop detector does
not see: a run that spends its graph step budget without leaving a report, a
research phase that keeps reading without producing anything, and a model that
degenerates into repeating the same text inside one tool argument.
"""

from typing import Literal

from pydantic import BaseModel, Field, ValidationInfo, field_validator, model_validator

from vassilflow.config._boolean_guards import reject_boolean

DEFAULT_EXPLORE_TOOLS: tuple[str, ...] = (
    "read_file",
    "read",
    "view",
    "cat",
    "ls",
    "list_dir",
    "glob",
    "grep",
    "search",
    "web_search",
    "web_fetch",
    "image_search",
    "history_search",
    "history_read",
)
DEFAULT_NEUTRAL_TOOLS: tuple[str, ...] = ("write_todos", "task_note", "tool_search")


class StepBudgetConfig(BaseModel):
    """Reserve the last model calls of a graph invocation for a handoff report."""

    enabled: bool = Field(default=True, description="Warn the model before the graph step limit and keep the last call for a report")
    wrap_up_model_calls: int = Field(default=3, ge=1, description="Remaining model calls at which the model is asked to wrap up")
    final_model_calls: int = Field(default=1, ge=1, description="Remaining model calls that run without tools so the run ends with a report")

    @field_validator("wrap_up_model_calls", "final_model_calls", mode="before")
    @classmethod
    def _reject_boolean(cls, value: object, info: ValidationInfo) -> object:
        return reject_boolean(value, info, kind="an integer")

    @model_validator(mode="after")
    def _validate_order(self) -> "StepBudgetConfig":
        if self.wrap_up_model_calls < self.final_model_calls:
            raise ValueError("wrap_up_model_calls must be >= final_model_calls")
        return self


class ResearchStallConfig(BaseModel):
    """Notice long read-only streaks and unchanged re-reads."""

    enabled: bool = Field(default=True, description="Track consecutive exploration tool calls without a producing action")
    mode: Literal["observe", "nudge"] = Field(default="nudge", description="observe records events only; nudge also tells the model")
    nudge_after: int = Field(default=8, ge=2, description="Consecutive exploration calls before the first notice")
    escalate_after: int = Field(default=16, ge=2, description="Consecutive exploration calls before a stronger notice")
    redundant_reads_nudge: int = Field(default=3, ge=1, description="Unchanged re-reads within one streak that also trigger the first notice")
    explore_tools: list[str] = Field(default_factory=lambda: list(DEFAULT_EXPLORE_TOOLS), description="Tool names counted as exploration")
    neutral_tools: list[str] = Field(default_factory=lambda: list(DEFAULT_NEUTRAL_TOOLS), description="Tool names that neither count nor end a streak")

    @field_validator("nudge_after", "escalate_after", "redundant_reads_nudge", mode="before")
    @classmethod
    def _reject_boolean(cls, value: object, info: ValidationInfo) -> object:
        return reject_boolean(value, info, kind="an integer")

    @model_validator(mode="after")
    def _validate_order(self) -> "ResearchStallConfig":
        if self.escalate_after < self.nudge_after:
            raise ValueError("escalate_after must be >= nudge_after")
        return self


class ArgumentRepetitionConfig(BaseModel):
    """Reject a tool call whose string argument ends in a runaway repetition."""

    enabled: bool = Field(default=True, description="Reject tool calls with a degenerate repeated tail in a string argument")
    min_chars: int = Field(default=2000, ge=200, description="Only string arguments at least this long are inspected")
    min_repeats: int = Field(default=10, ge=3, description="Consecutive copies of one unit needed to call it degenerate")
    min_coverage: float = Field(default=0.4, gt=0, le=1, description="Share of the argument the repeated tail must cover")
    max_period: int = Field(default=400, ge=8, description="Longest repeated unit, in characters, that is searched for")
    min_distinct_chars: int = Field(default=4, ge=1, description="A repeated unit needs this many distinct non-space characters, so separators and padding pass")

    @field_validator("min_chars", "min_repeats", "max_period", "min_distinct_chars", mode="before")
    @classmethod
    def _reject_boolean(cls, value: object, info: ValidationInfo) -> object:
        return reject_boolean(value, info, kind="an integer")


class ProgressGuardConfig(BaseModel):
    """Lead-agent progress guard: step budget, research stalls, repeated arguments."""

    enabled: bool = Field(default=True, description="Master switch for the progress guard")
    max_tracked_runs: int = Field(default=200, ge=1, description="Run scopes kept in memory per Gateway process")
    step_budget: StepBudgetConfig = Field(default_factory=StepBudgetConfig)
    research_stall: ResearchStallConfig = Field(default_factory=ResearchStallConfig)
    argument_repetition: ArgumentRepetitionConfig = Field(default_factory=ArgumentRepetitionConfig)

    @field_validator("max_tracked_runs", mode="before")
    @classmethod
    def _reject_boolean(cls, value: object, info: ValidationInfo) -> object:
        return reject_boolean(value, info, kind="an integer")
