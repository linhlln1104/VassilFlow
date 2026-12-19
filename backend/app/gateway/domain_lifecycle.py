"""Composition root for project-backed domain lifecycle adapters."""

from __future__ import annotations

import logging
from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Any

from fastapi import HTTPException, Request

from app.gateway.utils import sanitize_log_param
from vassilflow.config.agent_contract import DEFAULT_ASSISTANT_ID
from vassilflow.config.paths import Paths, get_paths
from vassilflow.runtime.lifecycle_journal import FileThreadLifecycleJournal
from vassilflow.runtime.thread_lifecycle import ThreadBranched, ThreadDeleted, ThreadLifecycleDispatcher

logger = logging.getLogger(__name__)


def build_thread_lifecycle_dispatcher(
    paths: Paths | None = None,
) -> ThreadLifecycleDispatcher:
    """Build lifecycle adapters enabled in this Gateway process."""

    paths = paths or get_paths()
    return ThreadLifecycleDispatcher(
        (),
        journal_factory=lambda user_id: FileThreadLifecycleJournal(
            paths.user_lifecycle_dir(user_id),
            owner_user_id=user_id,
        ),
    )


def _dispatcher(request: Request) -> ThreadLifecycleDispatcher | None:
    return getattr(request.app.state, "thread_lifecycle_dispatcher", None)


async def _abort(dispatcher: ThreadLifecycleDispatcher, intent: Any, error: BaseException) -> None:
    try:
        await dispatcher.abort_source(intent, error_type=type(error).__name__[:128])
    except Exception:
        logger.exception("Could not abort a thread lifecycle intent")


@asynccontextmanager
async def thread_deletion_lifecycle(request: Request, thread_id: str, *, user_id: str) -> AsyncGenerator[Callable[[], Awaitable[None]], None]:
    """Record the deletion intent and yield the step that commits it.

    The caller commits once the checkpoints are gone and while the thread row
    still exists, so a failed domain handler leaves the deletion retryable.
    """

    dispatcher = _dispatcher(request)
    if dispatcher is None:

        async def skip() -> None:
            return None

        yield skip
        return

    event = ThreadDeleted(user_id=user_id, thread_id=thread_id)
    intent = await dispatcher.prepare_thread_deleted(event)
    committing = False

    async def commit() -> None:
        nonlocal committing
        committing = True
        try:
            await dispatcher.commit_thread_deleted(intent, event)
        except Exception as exc:
            logger.exception("Could not finalize domain lifecycle for deleted thread %s", sanitize_log_param(thread_id))
            raise HTTPException(status_code=500, detail="Failed to finalize linked project lifecycle.") from exc

    try:
        yield commit
    except BaseException as exc:
        if not committing:
            await _abort(dispatcher, intent, exc)
        raise


@asynccontextmanager
async def thread_branch_lifecycle(
    request: Request,
    *,
    user_id: str,
    source_thread_id: str,
    target_thread_id: str,
    assistant_id: str | None,
) -> AsyncGenerator[Callable[[str], Awaitable[None]], None]:
    """Record the branch intent and yield the step that links domain projects.

    Linking is best-effort: the branch itself already exists by then.
    """

    dispatcher = _dispatcher(request)
    if dispatcher is None:

        async def skip(workspace_clone_mode: str) -> None:
            return None

        yield skip
        return

    def event(workspace_clone_mode: str) -> ThreadBranched:
        return ThreadBranched(
            user_id=user_id,
            source_thread_id=source_thread_id,
            target_thread_id=target_thread_id,
            assistant_id=assistant_id or DEFAULT_ASSISTANT_ID,
            workspace_clone_mode=workspace_clone_mode,
        )

    intent = await dispatcher.prepare_thread_branched(event("pending"))
    committing = False

    async def commit(workspace_clone_mode: str) -> None:
        nonlocal committing
        committing = True
        try:
            await dispatcher.commit_thread_branched(intent, event(workspace_clone_mode))
        except Exception:
            logger.warning("Could not project domain links onto branch %s", sanitize_log_param(target_thread_id), exc_info=True)

    try:
        yield commit
    except BaseException as exc:
        if not committing:
            await _abort(dispatcher, intent, exc)
        raise
