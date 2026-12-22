"""Enforce the data policy where models are built.

Two policies can apply to one call. The deployment's is
``model_policy.data_policy`` in the config. A project can add its own: work for
such a project runs inside :func:`project_model_policy`, and every task, thread
and subagent started from there inherits it through the context variable. A
project can only tighten the deployment's policy.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any

LOCAL_ONLY = "local_only"
# Stands in for a project ID when the user asked for local models for one run.
# A project ID is a UUID, so the two cannot collide.
THIS_RUN = "@run"
# Thread metadata, set by the server only: the projects whose files or messages
# a thread was made from. Their policies apply to it although it is not theirs.
THREAD_POLICY_PROJECTS_KEY = "vassilflow_policy_project_ids"

_local_only_project: ContextVar[str | None] = ContextVar("vassilflow_local_only_project", default=None)


class ModelDataPolicyError(ValueError):
    """A model was requested that the data policy forbids."""


@contextmanager
def project_model_policy(project_id: str | None) -> Iterator[None]:
    """Run the block for the ``local_only`` project ``project_id``, or for none."""
    token = _local_only_project.set(project_id)
    try:
        yield
    finally:
        _local_only_project.reset(token)


def local_only_project() -> str | None:
    """The project that restricts the current work to local models, if any."""
    return _local_only_project.get()


def deployment_data_policy(app_config: Any) -> str:
    policy = getattr(app_config, "model_policy", None)
    return getattr(policy, "data_policy", "any") or "any"


def data_policy(app_config: Any) -> str:
    """The stricter of the deployment's policy and the current project's."""
    return LOCAL_ONLY if local_only_project() else deployment_data_policy(app_config)


def project_restricts_models(app_config: Any = None) -> bool:
    """Whether the current work must stay on local models while other work need not.

    Text from here must not reach a place that feeds that other work, such as
    the user's memory. The config is loaded only when a project restricts.
    """
    if local_only_project() is None:
        return False
    if app_config is None:
        from vassilflow.config.app_config import get_app_config

        app_config = get_app_config()
    return deployment_data_policy(app_config) != LOCAL_ONLY


def model_allowed(model_config: Any, app_config: Any) -> bool:
    """Return whether the data policy allows calling ``model_config``."""
    if data_policy(app_config) != LOCAL_ONLY:
        return True
    return getattr(model_config, "locality", "unknown") == "local"


def enforce_model_data_policy(model_config: Any, app_config: Any) -> None:
    """Raise before a model client exists if the data policy forbids the model."""
    if model_allowed(model_config, app_config):
        return
    locality = getattr(model_config, "locality", "unknown")
    source = "model_policy.data_policy"
    if project_restricts_models(app_config):
        source = "this run's model strategy" if local_only_project() == THIS_RUN else "the data policy of this chat's project, or of a project whose text this chat holds,"
    raise ModelDataPolicyError(
        f"Model {model_config.name!r} is not allowed: {source} is 'local_only', and the model's locality is {locality!r}. Choose a model declared local. The operator sets locality: local on models that run on infrastructure they control."
    )
