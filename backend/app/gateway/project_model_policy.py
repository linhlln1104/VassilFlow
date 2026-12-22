"""Which models a request may use, and which strategy picks one.

Finds the project data policy that applies to a thread.

``resolve_project_context`` may fail without failing the run, because a run
without project instructions is still useful. A policy must not fail that way:
when it cannot be read, the request is refused.
"""

from __future__ import annotations

import logging
import mimetypes
from collections.abc import AsyncIterator, Iterable, Mapping
from contextlib import asynccontextmanager
from typing import Any

from fastapi import HTTPException, Request

from vassilflow.models.data_policy import LOCAL_ONLY, THIS_RUN, THREAD_POLICY_PROJECTS_KEY, ModelDataPolicyError, enforce_model_data_policy, local_only_project, project_model_policy
from vassilflow.models.routing import MANUAL, available_strategies, default_strategy
from vassilflow.persistence.thread_meta import THREAD_PROJECT_METADATA_KEY

logger = logging.getLogger(__name__)


def policy_projects(record: Mapping[str, Any] | None) -> list[str]:
    """The projects whose policy applies to a thread: its own, then those it was made from."""
    metadata = (record or {}).get("metadata")
    if not isinstance(metadata, Mapping):
        return []
    inherited = metadata.get(THREAD_POLICY_PROJECTS_KEY)
    ids = [metadata.get(THREAD_PROJECT_METADATA_KEY), *(inherited if isinstance(inherited, list) else [])]
    return list(dict.fromkeys(i for i in ids if isinstance(i, str) and i))


async def thread_policy_projects(app: Any, thread_id: str | None) -> list[str]:
    """``policy_projects`` for a thread whose access the caller has checked.

    A side chat quotes the chat it was opened from, so that chat counts too.
    """
    store = getattr(app.state, "thread_store", None)
    if store is None or not thread_id:
        return []
    record = await store.get(thread_id, user_id=None)
    ids = policy_projects(record)
    metadata = (record or {}).get("metadata") or {}
    if metadata.get("vassilflow_sidecar") is True and isinstance(parent := metadata.get("parent_thread_id"), str):
        ids += policy_projects(await store.get(parent, user_id=None))
    return ids


async def keep_thread_policy(store: Any, thread_id: str, project_id: str | None) -> None:
    """Record on the thread that ``project_id`` restricted a run in it.

    The run may have read the project's text from elsewhere (a side chat's
    parent, a referenced conversation, the chat a scheduled task came from).
    That text is now in this thread, so its later runs stay restricted too.
    """
    if store is None or project_id in (None, THIS_RUN):
        return
    try:
        record = await store.get(thread_id, user_id=None)
        if record is None or project_id in policy_projects(record):
            return
        inherited = (record.get("metadata") or {}).get(THREAD_POLICY_PROJECTS_KEY)
        ids = [*(inherited if isinstance(inherited, list) else []), project_id]
        await store.update_metadata(thread_id, {THREAD_POLICY_PROJECTS_KEY: ids}, touch=False, user_id=None)
    except Exception as exc:
        logger.exception("Could not record the project data policy on thread %s", thread_id)
        raise HTTPException(status_code=503, detail="The project's data policy could not be recorded, so no model was called. Try again.") from exc


async def find_local_only_project(app: Any, *thread_ids: str | None, project_ids: Iterable[str | None] = ()) -> str | None:
    """The first ``local_only`` project behind the threads or among ``project_ids``.

    The rows are read without an owner filter: the caller has checked access,
    and a row that belongs to someone else must not turn the policy off.
    """
    projects = getattr(getattr(app, "state", None), "project_repo", None)
    if projects is None:
        return None
    try:
        ids = [i for i in project_ids if i]
        for thread_id in thread_ids:
            ids += await thread_policy_projects(app, thread_id)
        for project_id in dict.fromkeys(ids):
            row = await projects.get(project_id, user_id=None)
            if row is not None and row.get("data_policy") == LOCAL_ONLY:
                return project_id
    except Exception as exc:
        logger.exception("Could not read the project data policy")
        raise HTTPException(status_code=503, detail="The project's data policy could not be read, so no model was called. Try again.") from exc
    return None


@asynccontextmanager
async def thread_model_policy(request: Request, thread_id: str | None, *, project_id: str | None = None) -> AsyncIterator[None]:
    """Apply the thread's project policy to a model call made outside a run."""
    found = local_only_project() or await find_local_only_project(getattr(request, "app", None), thread_id, project_ids=(project_id,))
    with project_model_policy(found):
        yield


def _has_image(message: Any) -> bool:
    content = getattr(message, "content", None)
    if isinstance(content, list) and any(isinstance(block, Mapping) and block.get("type") in {"image", "image_url", "input_image"} for block in content):
        return True
    files = (getattr(message, "additional_kwargs", None) or {}).get("files")
    names = [f.get("filename") or f.get("path") or "" for f in files if isinstance(f, Mapping)] if isinstance(files, list) else []
    return any((mimetypes.guess_type(str(name))[0] or "").startswith("image/") for name in names)


def requested_model_strategy(app_config: Any, context: Mapping[str, Any]) -> str | None:
    """The strategy that picks this run's model, or None when the run keeps the usual order."""
    requested = context.get("model_strategy")
    if requested in (None, MANUAL):
        if requested is None and not context.get("model_name") and (strategy := default_strategy(app_config)) != MANUAL:
            return strategy
        return None
    if context.get("model_selection_requested"):
        raise HTTPException(status_code=400, detail="model_strategy cannot be combined with model_selection_requested, which requires one model.")
    if requested not in available_strategies(app_config):
        raise HTTPException(status_code=400, detail=f"Model strategy {str(requested)[:40]!r} is not available. Pick a model, or see model_policy.routing in config.yaml.")
    return requested


async def model_routing(request: Request, thread_id: str, strategy: str, context: Mapping[str, Any], graph_input: Any) -> dict[str, Any]:
    """What admission pins for the assembly: the strategy and facts about this run."""
    messages = graph_input.get("messages") if isinstance(graph_input, Mapping) else None
    pinned = {"strategy": strategy, "requested": bool(context.get("model_strategy")), "needs_vision": any(map(_has_image, messages if isinstance(messages, list) else []))}
    if strategy == "auto":
        try:
            pinned["previous_verdict"] = await _previous_verdict(request, thread_id)
        except Exception:  # noqa: BLE001 - the verdict only moves the choice one step
            logger.warning("Could not read how the last run of thread %s ended", thread_id, exc_info=True)
    return pinned


async def _previous_verdict(request: Request, thread_id: str) -> str | None:
    from app.gateway.deps import get_run_event_store, get_run_store
    from vassilflow.runtime.runs.verification import RUN_VERIFICATION_EVENT_TYPE

    runs = await get_run_store(request).list_by_thread(thread_id, user_id=None, limit=1)
    if not runs:
        return None
    events = await get_run_event_store(request).list_events(thread_id, runs[0]["run_id"], event_types=[RUN_VERIFICATION_EVENT_TYPE], limit=1, user_id=None)
    content = events[0].get("content") if events else None
    return content.get("verdict") if isinstance(content, Mapping) else None


def refuse_forbidden_models(app_config: Any, *names: Any) -> None:
    """400 for a requested model the current policy forbids."""
    for name in names:
        model = app_config.get_model_config(name) if isinstance(name, str) and name else None
        if model is None:
            continue
        try:
            enforce_model_data_policy(model, app_config)
        except ModelDataPolicyError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from None
