"""Private runtime context keys shared across VassilFlow runtime components."""

from collections.abc import Mapping
from typing import Final

MCP_BROWSER_USER_CONTEXT_KEY: Final[str] = "__vassilflow_mcp_browser_user"

CURRENT_RUN_PRE_EXISTING_MESSAGE_IDS_KEY: Final[str] = "__vassilflow_pre_run_message_ids"

# Server-authored checkpoint metadata that binds materialized state to the
# agent policy which produced it. The sentinel is intentionally not a valid
# custom-agent name, so a missing/invalid legacy value cannot be confused with
# the default agent and accidentally authorize a memory write.
CHECKPOINT_AGENT_NAME_METADATA_KEY: Final[str] = "vassilflow_agent_name"
DEFAULT_AGENT_NAME_METADATA_VALUE: Final[str] = "__default__"

# Server-owned pinned project snapshot for a run, resolved once at admission
# (spec §7.1). Holds ``{project_id, name, instructions, shelf, shelf_hash}``.
# Clients can never supply it: it is popped from both run-config sections at
# Gateway admission and refused by the run worker's runtime-context merge.
PROJECT_CONTEXT_KEY: Final[str] = "__vassilflow_project_context"
AGENT_AUTH_CONTEXT_KEY: Final[str] = "__vassilflow_mcp_agent_authority"
# Server-owned harness overlay for one run (harness search rollouts and a
# project's approved harness). Pinned at admission like the project snapshot;
# a client-supplied value is popped from both run-config sections.
HARNESS_OVERLAY_CONTEXT_KEY: Final[str] = "__vassilflow_harness_overlay"
# Server-owned project ID that lets one host-started run (a harness search
# rollout, a work board step) use the project's offline test runner. The
# operator's grant for that owner and project still decides. Pinned and
# stripped like the overlay.
PROJECT_TEST_CONTEXT_KEY: Final[str] = "__vassilflow_project_test_run"
# The run's project may run its code: the choice its owner stored
# (``environment``, ``entry``). The operator's config says which image that is, so
# a removed environment stops working at once. Pinned and stripped like the overlay.
PROJECT_CHECKS_CONTEXT_KEY: Final[str] = "__vassilflow_project_checks"
# True for a run that a host service (the work board, harness search) started on
# a private copy of the files. The built-in tools that change only that copy then
# need no tool approval: starting the item or experiment covered them.
PRIVATE_WORKSPACE_CONTEXT_KEY: Final[str] = "__vassilflow_private_workspace"
# What a host-started step does with its files, ``work`` or ``read``. The agent
# then goes without the tools that only a chat, or only a writer, needs
# (``agents/step_role.py``). Pinned and stripped like the overlay.
STEP_ROLE_CONTEXT_KEY: Final[str] = "__vassilflow_step_role"
# Host object through which an interactive chat proposes work items to its owner.
# The worker sets it; a client value is refused like every other key here.
WORK_CAPABILITY_CONTEXT_KEY: Final[str] = "__work_capability"
# The strategy that picks this run's model, with what admission knows about the
# run. The Gateway pins it; clients ask for one through ``model_strategy``.
MODEL_ROUTING_CONTEXT_KEY: Final[str] = "__vassilflow_model_routing"


def checkpoint_agent_binding_metadata(metadata: object) -> dict[str, str]:
    """Copy a checkpoint's server-authored agent binding for a state rewrite.

    Callers must pass persisted checkpoint metadata, never request metadata.
    Missing or malformed values remain unbound so memory writes fail closed.
    """
    if not isinstance(metadata, Mapping):
        return {}
    value = metadata.get(CHECKPOINT_AGENT_NAME_METADATA_KEY)
    if not isinstance(value, str) or not value:
        return {}
    return {CHECKPOINT_AGENT_NAME_METADATA_KEY: value}
