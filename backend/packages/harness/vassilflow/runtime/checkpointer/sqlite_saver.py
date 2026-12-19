"""SQLite checkpoint saver whose writes survive task cancellation."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.base import ChannelVersions, Checkpoint, CheckpointMetadata
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from vassilflow.utils.file_io import await_drained


class DrainedSqliteSaver(AsyncSqliteSaver):
    """Finish every checkpoint write before delivering a cancellation.

    The saver keeps one connection for the Gateway's lifetime and commits in a
    separate await after the statement. A cancellation between the two leaves
    the transaction open on that connection, and with it the write lock of the
    database file that runs, threads and users share, until the next checkpoint
    write commits.
    """

    async def aput(self, config: RunnableConfig, checkpoint: Checkpoint, metadata: CheckpointMetadata, new_versions: ChannelVersions) -> RunnableConfig:
        return await await_drained(super().aput(config, checkpoint, metadata, new_versions))

    async def aput_writes(self, config: RunnableConfig, writes: Sequence[tuple[str, Any]], task_id: str, task_path: str = "") -> None:
        await await_drained(super().aput_writes(config, writes, task_id, task_path))

    async def adelete_thread(self, thread_id: str) -> None:
        await await_drained(super().adelete_thread(thread_id))
