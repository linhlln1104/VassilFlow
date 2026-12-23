"""Puts the finished work of an agent into the conversation that asked for it.

Harness search and the work board let agents work on a copy of a conversation's
files. When the owner accepts a result, the files and a note for the agent of
that conversation go there together, or not at all. The conversation may have
moved on meanwhile: a file that changed there since the copy was made, and
differs from the result, is never overwritten.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import shutil
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.gateway.history_seed import reserve_history_write, write_history_seed
from app.gateway.hitl_approval import reject_new_run_when_approval_pending
from app.gateway.services import build_thread_checkpoint_state_mutation_accessor, ensure_checkpoint_history_seeded
from vassilflow.config.paths import get_paths
from vassilflow.harness_search import evidence
from vassilflow.runtime.context_keys import checkpoint_agent_binding_metadata
from vassilflow.runtime.goal import goal_thread_lock
from vassilflow.runtime.journal import build_checkpoint_history_seed_events

logger = logging.getLogger(__name__)


class ResultUnavailableError(ValueError):
    """There is no such result to deliver, or no conversation to deliver it to."""


class DeliveryConflictError(RuntimeError):
    """The conversation's files changed since the work started."""

    def __init__(self, files: list[str]) -> None:
        super().__init__("These files changed in the conversation since the work started: " + ", ".join(files[:20]))
        self.files = files


@dataclass(frozen=True)
class Result:
    """What goes into the conversation.

    ``changed`` are paths below both ``files`` (the result) and the
    conversation's folder; one that is missing in ``files`` was deleted.
    ``seed`` is the copy that the work started from. What is replaced is kept
    under ``kept``. ``aside`` names a folder of the conversation for the files
    that clash with the owner's; without it a clash stops the delivery.
    ``messages`` gets the paths that clashed, whose files stay the owner's. What
    it returns becomes part of the agent's state, and of what the owner sees when
    ``visible``; the ID of its first message always stays the same.
    """

    node: str
    messages: Callable[[Sequence[str]], Sequence[Any]]
    changed: Sequence[str]
    files: Path
    seed: Path
    kept: Path
    artifacts: Sequence[str] = ()
    visible: bool = True
    aside: str | None = None


async def _nothing() -> None:
    return None


async def deliver(
    request: Any,
    user_id: str,
    thread_id: str,
    result: Result,
    *,
    begin: Callable[[], Awaitable[Any]] = _nothing,
    undone: Callable[[], Awaitable[Any]] = _nothing,
    finish: Callable[[list[str]], Awaitable[Any]],
) -> Any:
    """Deliver ``result`` and return what ``finish`` returns; it gets the paths that clashed.

    ``begin`` runs once the conversation is held and refuses by raising.
    ``undone`` runs when nothing of the result stayed. A delivery that broke off
    after the agent's state was written is completed by a second call.
    """
    folder = get_paths().sandbox_user_data_dir(thread_id, user_id=user_id)
    first = result.messages([])[0].id
    async with goal_thread_lock(thread_id):
        # A thread older than the event feed gets its history there first, or this turn would hide it.
        await ensure_checkpoint_history_seeded(request, thread_id=thread_id, assistant_id=None)
        async with reserve_history_write(request, thread_id, user_id) as reservation:
            await reject_new_run_when_approval_pending(request, thread_id)
            # A delete may have won since the caller's access was checked.
            if not await request.app.state.thread_store.check_access(thread_id, user_id, require_existing=True):
                raise ResultUnavailableError("The conversation was deleted")
            accessor, config = await build_thread_checkpoint_state_mutation_accessor(request, thread_id=thread_id, as_node=result.node)

            async def told() -> bool:
                """Whether the agent's state already holds the result."""
                values = getattr(await accessor.aget(config), "values", None) or {}
                return any(getattr(message, "id", None) == first for message in values.get("messages") or [])

            begun = await told()
            await begin()
            clashes: list[str] = []
            if not begun:
                try:
                    clashes = await _write(result, folder, accessor, config, told)
                except BaseException:
                    # Nothing of it stayed, so every decision is open again.
                    await undone()
                    raise
            if result.visible:
                shown = await request.app.state.run_event_store.list_messages(thread_id, limit=200, user_id=None)
                if not any(isinstance(event.get("content"), Mapping) and event["content"].get("id") == first for event in shown):
                    events = build_checkpoint_history_seed_events(list(result.messages(clashes)), thread_id=thread_id, run_id_prefix="")
                    # The host's turns have a number for a run id; this one belongs to the result alone.
                    turn = f"checkpoint-seed-{thread_id}-{int(hashlib.sha256(first.encode()).hexdigest()[:15], 16)}"
                    await write_history_seed(request, [{**event, "run_id": turn} for event in events], reservation=reservation, seed_kind="checkpoint", thread=reservation.thread if reservation else None)
            return await finish(clashes)


async def _write(result: Result, folder: Path, accessor: Any, config: Mapping[str, Any], told: Callable[[], Awaitable[bool]]) -> list[str]:
    """The files and the agent's state, both or neither; returns the paths that clashed."""

    def write_files() -> tuple[list[str], Path, list[str], bool]:
        clashes = evidence.merge_conflicts(result.changed, evidence.changed_files(result.seed, folder), result.files, folder)
        if clashes and result.aside is None:
            raise DeliveryConflictError(clashes)
        put = [rel for rel in result.changed if rel not in clashes]
        # An attempt that broke off keeps its folder: it may hold the only originals.
        kept = result.kept / str(sum(1 for _ in result.kept.iterdir()) + 1 if result.kept.is_dir() else 1)
        evidence.put_changes(put, result.files, folder, kept)
        # A file that the work deleted and the owner changed simply stays.
        extra = [rel for rel in clashes if (result.files / rel).is_file()]
        made = bool(extra) and not (folder / result.aside).exists()
        try:
            if extra:
                evidence.copy_changes(extra, result.files, folder / result.aside)
        except BaseException:
            undo(put, kept, made)
            raise
        return put, kept, clashes, made

    def undo(put: Sequence[str], kept: Path, made: bool) -> None:
        evidence.undo_changes(put, folder, kept)
        if made:
            shutil.rmtree(folder / result.aside, ignore_errors=True)

    try:
        put, kept, clashes, made = await asyncio.to_thread(write_files)
    except evidence.UnsafeTargetError as exc:
        raise ResultUnavailableError(f"This result does not fit into the conversation's files: {exc}") from exc
    artifacts = [path for path in result.artifacts if (folder / path.removeprefix("/mnt/user-data/")).is_file()]
    try:
        binding = checkpoint_agent_binding_metadata(await accessor.aget_metadata(config))
        await accessor.aupdate({**config, "metadata": binding}, {"messages": list(result.messages(clashes)), "artifacts": artifacts}, as_node=result.node)
    except BaseException:
        try:
            if await told():
                return clashes
        except Exception:
            logger.warning("Could not read the state of the conversation after a failed write; its files go back", exc_info=True)
        # The agent does not know about the files, so they go back.
        await asyncio.to_thread(undo, put, kept, made)
        raise
    return clashes
