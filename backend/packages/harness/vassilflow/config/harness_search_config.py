"""Configuration for harness search: improve one request around its own runs."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Role = Literal["executor", "inv", "dom", "compose", "select", "reflect"]


class RoleModel(BaseModel):
    """What one role of an experiment runs on. An unset field follows ``editor_model``, then the request."""

    model_config = ConfigDict(extra="forbid")

    model: str | None = Field(default=None, max_length=200, description="Name of a configured model")
    reasoning_effort: str | None = Field(default=None, max_length=32, description="Reasoning effort, as far as the model supports it; what really ran is in the experiment's record")
    thinking_enabled: bool | None = Field(default=None, description="Thinking on or off, as far as the model supports it")


class HarnessSearchConfig(BaseModel):
    """Off by default. An experiment runs the user's request several times on copies.

    One experiment with ``k`` makes ``4k`` rollouts of the request and ``3k``
    editing sessions, plus one selection session when there is a choice and one
    reflection session. The ``focused`` mode makes ``2k + 1`` rollouts and ``k``
    editing sessions. Every rollout starts from the same frozen copy of the
    source thread's files, and the thread changes only when its owner accepts a
    result.
    """

    enabled: bool = Field(default=False, description="Allow starting harness-search experiments through the Gateway API")
    max_k: int = Field(default=2, ge=1, le=5, description="Largest k an experiment may request; one experiment costs 4k rollouts and 3k editing sessions")
    profile: Literal["reference", "optimized"] = Field(
        default="reference",
        description="Method when a request names none. reference: the published method, which chooses among the composed results only. optimized: every valid result takes part, those of the unmodified agent too",
    )
    editor_model: str | None = Field(default=None, description="Configured model for the sessions that edit, choose and reflect; None uses the model of the request")
    roles: dict[Role, RoleModel] = Field(default_factory=dict, description="Model and reasoning effort per role; executor is the agent that does the request")
    light_sessions: bool | None = Field(default=None, description="Give editing, selection and reflection sessions file tools and a short prompt instead of the whole chat agent; None: only in the optimized profile")
    components: list[Literal["scripts", "agents", "hooks"]] = Field(default_factory=list, description="What a harness may hold beyond instructions; scripts also need script_environment")
    script_environment: str | None = Field(default=None, max_length=64, description="Name of the project_checks environment in which scripts run, without a network and on a copy of the files; None: no script runs")
    reuse_unchanged: bool = Field(default=False, description="Do not run a harness again that equals one already run; optimized profile only")
    stop_when_verified: bool = Field(default=False, description="Take a base result at once when the host's own checks confirmed it; optimized profile only")
    stop_when_identical: bool = Field(default=False, description="Take the base result at once when all base runs left the same files; optimized profile only")
    library_scope: Literal["project", "setup"] = Field(default="project", description="Lessons an experiment reads: all of its project, or only those from the same profile, mode, k and model")
    max_run_tokens: int | None = Field(default=None, ge=1000, description="Cap on the tokens of one rollout or session; None is no cap")
    max_run_calls: int | None = Field(default=None, ge=1, description="Cap on the model calls of one rollout or session; None is no cap")
    max_experiment_tokens: int | None = Field(default=None, ge=1000, description="Cap on the tokens of a whole experiment, runs that go on at the same time included; None is no cap")
    max_experiment_calls: int | None = Field(default=None, ge=1, description="Cap on the model calls of a whole experiment; None is no cap")
    max_parallel: int = Field(default=1, ge=1, le=8, description="Rollouts or sessions of one phase that run at the same time; keep 1 for a local model server with few slots")
    rollout_timeout_seconds: int = Field(default=3600, ge=60, le=6 * 3600, description="Wall time for one rollout or session before it is cancelled")
    max_experiment_seconds: int = Field(default=12 * 3600, ge=600, le=48 * 3600, description="Wall time for a whole experiment; the remaining steps are skipped, and a finished rollout can still be accepted")
    rollout_recursion_limit: int | None = Field(default=1000, ge=50, le=5000, description="Step budget for each rollout, as in the web chat; None uses the Gateway default, which can end a rollout after a few model calls")
    session_recursion_limit: int = Field(default=400, ge=50, le=5000, description="Step budget for each editing, selection and reflection session")
