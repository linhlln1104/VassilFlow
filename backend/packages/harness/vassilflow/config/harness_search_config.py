"""Configuration for harness search (the Propose/Probe/Compose/Evaluate loop)."""

from pydantic import BaseModel, Field


class HarnessSearchConfig(BaseModel):
    """Off by default. An experiment runs the user's task several times on copies.

    One experiment with ``k`` makes ``4k`` task rollouts and ``3k`` proposer
    sessions, plus one selection and one reflection session, all on the
    configured models. Every rollout starts from the same frozen copy of the
    source thread's files, so the original thread is never written.
    """

    enabled: bool = Field(default=False, description="Allow starting harness-search experiments through the Gateway API")
    max_k: int = Field(default=2, ge=1, le=4, description="Largest k an experiment may request; one experiment costs 4k rollouts and 3k proposer sessions")
    rollout_timeout_seconds: int = Field(default=3600, ge=60, le=6 * 3600, description="Wall time for one task rollout or proposer session before it is cancelled")
    max_experiment_seconds: int = Field(default=12 * 3600, ge=600, le=48 * 3600, description="Wall time for a whole experiment; the remaining steps are skipped and the base harness is kept")
    rollout_recursion_limit: int | None = Field(default=None, ge=50, le=5000, description="Step budget for each task rollout; None uses the Gateway default")
    session_recursion_limit: int = Field(default=400, ge=50, le=5000, description="Step budget for each proposer, selection and reflection session")
    apply_approved: bool = Field(default=False, description="Apply a project's approved harness to that project's ordinary runs")
