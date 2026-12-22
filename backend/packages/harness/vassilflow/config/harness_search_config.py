"""Configuration for harness search: improve one request around its own runs."""

from pydantic import BaseModel, Field


class HarnessSearchConfig(BaseModel):
    """Off by default. An experiment runs the user's request several times on copies.

    One experiment with ``k`` makes ``4k`` rollouts of the request and ``3k``
    editing sessions, plus one selection session when ``k`` is above 1 and one
    reflection session. Every rollout starts from the same frozen copy of the
    source thread's files, and the thread changes only when its owner accepts a
    result.
    """

    enabled: bool = Field(default=False, description="Allow starting harness-search experiments through the Gateway API")
    max_k: int = Field(default=2, ge=1, le=4, description="Largest k an experiment may request; one experiment costs 4k rollouts and 3k editing sessions")
    editor_model: str | None = Field(default=None, description="Configured model for the sessions that edit, choose and reflect; None uses the model of the request")
    max_parallel: int = Field(default=1, ge=1, le=8, description="Rollouts or sessions of one phase that run at the same time; keep 1 for a local model server with few slots")
    rollout_timeout_seconds: int = Field(default=3600, ge=60, le=6 * 3600, description="Wall time for one rollout or session before it is cancelled")
    max_experiment_seconds: int = Field(default=12 * 3600, ge=600, le=48 * 3600, description="Wall time for a whole experiment; the remaining steps are skipped, and a finished rollout can still be accepted")
    rollout_recursion_limit: int | None = Field(default=1000, ge=50, le=5000, description="Step budget for each rollout, as in the web chat; None uses the Gateway default, which can end a rollout after a few model calls")
    session_recursion_limit: int = Field(default=400, ge=50, le=5000, description="Step budget for each editing, selection and reflection session")
