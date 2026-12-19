"""Bind each Gateway run and thread to one canonical Agent identity.

The run routes accept two spellings of the same choice: ``assistant_id`` names
the Agent, or ``assistant_id`` is the lead agent and ``agent_name`` in the run
context names it. Both resolve here, before anything else reads the request.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Mapping
from typing import Any

from fastapi import HTTPException

from app.gateway.utils import sanitize_log_param
from vassilflow.config.agent_contract import CanonicalAgentIdentity, resolve_agent_identity, validate_agent_identity_claim
from vassilflow.config.builtin_agents import is_builtin_agent
from vassilflow.domain_capabilities import CAPABILITY_INPUTS_CONTEXT_KEY

logger = logging.getLogger(__name__)

THREAD_BINDING_CONFLICT = "Thread is bound to assistant"

# The lead-agent factory derives the runtime policy from the stored Agent. A
# request must not be able to supply, widen or fake it in either config section.
SERVER_OWNED_POLICY_CONTEXT_KEYS: frozenset[str] = frozenset(
    {
        "assistant_id",
        "agent_allowed_tools",
        "agent_allow_acp_agents",
        "agent_allow_mcp_tools",
        "agent_allow_plugin_mcp_tools",
        "agent_bound_mcp_servers",
        "agent_data_access",
        "agent_policy",
        CAPABILITY_INPUTS_CONTEXT_KEY,
    }
)
_SERVER_OWNED_METADATA_KEYS: frozenset[str] = frozenset(
    {
        "assistant_id",
        "agent_origin",
        "tool_groups",
        "allowed_tools",
        "agent_data_access",
        "agent_allow_acp_agents",
        "agent_allow_mcp_tools",
        "agent_allow_plugin_mcp_tools",
        "agent_bound_mcp_servers",
        "agent_policy_version",
        "available_skills",
    }
)


def sanitize_run_metadata(metadata: Mapping[str, Any] | None, identity: CanonicalAgentIdentity | None = None) -> dict[str, Any]:
    """Drop runtime-owned policy claims from client metadata.

    ``agent_name`` is a display label for threads. It stays only when it names
    the Agent that really runs.
    """

    if not metadata:
        return {}
    cleaned = {key: value for key, value in metadata.items() if key not in _SERVER_OWNED_METADATA_KEYS}
    if "agent_name" in cleaned and (identity is None or cleaned["agent_name"] != identity.agent_name):
        cleaned.pop("agent_name")
    return cleaned


def strip_policy_context_keys(config: dict[str, Any]) -> None:
    """Remove policy claims from both sections of an assembled run config."""

    for section in ("context", "configurable"):
        value = config.get(section)
        if isinstance(value, dict):
            for key in SERVER_OWNED_POLICY_CONTEXT_KEYS:
                value.pop(key, None)


def _agent_name_claims(body: Any) -> list[tuple[str, Any]]:
    claims: list[tuple[str, Any]] = []
    config = getattr(body, "config", None)
    if isinstance(config, Mapping):
        # ``build_run_config`` ignores ``configurable`` when ``context`` is sent.
        for name in ("context", "configurable"):
            section = config.get(name)
            if isinstance(section, Mapping) and "agent_name" in section:
                claims.append((f"config.{name}", section["agent_name"]))
    context = getattr(body, "context", None)
    if isinstance(context, Mapping) and "agent_name" in context:
        claims.append(("context", context["agent_name"]))
    return [(source, value) for source, value in claims if value is not None]


def _requests_bootstrap(body: Any) -> bool:
    config = getattr(body, "config", None)
    sections = [getattr(body, "context", None)]
    if isinstance(config, Mapping):
        sections += [config.get("context"), config.get("configurable")]
    return any(isinstance(section, Mapping) and section.get("is_bootstrap") is True for section in sections)


def _parse_agent_choice(value: Any, *, field: str) -> CanonicalAgentIdentity:
    from app.gateway.services import custom_agent_name

    if not isinstance(value, str):
        raise HTTPException(status_code=422, detail=f"Invalid {field}: expected a string, got {type(value).__name__}.")
    try:
        # Keeps the wording that thread creation and state reads use.
        custom_agent_name(value, field=field)
        return resolve_agent_identity(value)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


def resolve_run_agent_identity(body: Any) -> CanonicalAgentIdentity:
    """Return the one Agent a run request selects.

    A value that cannot name an Agent is rejected with 422, and two values that
    name different Agents with 400. During bootstrap ``agent_name`` names the
    Agent that ``setup_agent`` will create, so the run itself belongs to the
    lead agent.
    """

    requested = getattr(body, "assistant_id", None)
    identity = _parse_agent_choice(requested, field="assistant_id") if requested else resolve_agent_identity(None)
    claims = _agent_name_claims(body)
    if _requests_bootstrap(body):
        for _source, value in claims:
            if is_builtin_agent(_parse_agent_choice(value, field="agent_name").agent_name):
                raise HTTPException(status_code=400, detail="bootstrap must name a new personal Agent")
        return identity
    for source, value in claims:
        claimed = _parse_agent_choice(value, field="agent_name")
        if identity.is_default:
            identity = claimed
            continue
        try:
            validate_agent_identity_claim(identity, value, source=source)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    return identity


async def enforce_thread_agent_identity(
    thread_store: Any,
    thread_id: str,
    identity: CanonicalAgentIdentity,
    *,
    bind: bool = True,
    trusted_caller: bool = False,
    timeout: float | None = None,
) -> None:
    """Keep one Agent for the lifetime of a thread.

    Threads created before the binding existed are stored as the lead agent or
    with no Agent. They are bound now when their metadata already names this
    Agent, when nothing was stored, or when a server-side caller (channels,
    scheduler) chose the Agent. ``bind=False`` only checks. The caller has
    already verified access to the thread.

    An unreachable thread store does not block a run: after ``timeout`` seconds,
    or when the store fails, the check is skipped with a warning, as the other
    thread metadata reads of run admission are.
    """

    try:
        async with asyncio.timeout(timeout):
            await _enforce_thread_agent_identity(thread_store, thread_id, identity, bind=bind, trusted_caller=trusted_caller)
    except HTTPException:
        raise
    except Exception:
        logger.warning("Could not check the Agent of thread %s; the run continues", sanitize_log_param(thread_id), exc_info=True)


async def _enforce_thread_agent_identity(thread_store: Any, thread_id: str, identity: CanonicalAgentIdentity, *, bind: bool, trusted_caller: bool) -> None:
    record = await thread_store.get(thread_id)
    if record is None:
        # An accessible thread without an owner is invisible to a scoped read.
        record = await thread_store.get(thread_id, user_id=None)
    if not isinstance(record, Mapping):
        return
    stored_id = record.get("assistant_id")
    try:
        stored = resolve_agent_identity(stored_id or None)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail="Thread has an invalid stored assistant identity") from exc
    if stored.assistant_id == identity.assistant_id:
        if not stored_id and bind:
            # Record the lead agent too, so a later run cannot rebind the thread.
            await thread_store.update_assistant_id(thread_id, identity.assistant_id, user_id=None)
        return

    if stored.is_default:
        metadata = record.get("metadata")
        names = [metadata.get(key) for key in ("agent_name", "channel_agent_name")] if isinstance(metadata, Mapping) else []
        if not stored_id or trusted_caller or identity.agent_name in names:
            if bind:
                await thread_store.update_assistant_id(thread_id, identity.assistant_id, user_id=None)
            return

    raise HTTPException(
        status_code=409,
        detail=f"{THREAD_BINDING_CONFLICT} {stored.assistant_id!r}, not {identity.assistant_id!r}",
    )


__all__ = [
    "SERVER_OWNED_POLICY_CONTEXT_KEYS",
    "THREAD_BINDING_CONFLICT",
    "enforce_thread_agent_identity",
    "resolve_run_agent_identity",
    "sanitize_run_metadata",
    "strip_policy_context_keys",
]
