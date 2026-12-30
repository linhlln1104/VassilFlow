"""Serialize SQLite checkpoint writes through commit or rollback."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator, Coroutine, Sequence
from contextlib import asynccontextmanager
from typing import Any

import aiosqlite
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.base import ChannelVersions, Checkpoint, CheckpointMetadata, SerializerProtocol
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from vassilflow.utils.file_io import await_drained

logger = logging.getLogger(__name__)

# As the engine's connections to the same file. With the driver's 5 s, a busy
# machine ends a whole run with "database is locked".
SQLITE_BUSY_SECONDS = 30.0


async def _rollback_or_close(conn: aiosqlite.Connection, cause: BaseException) -> None:
    """Never let another writer commit a transaction we could not roll back."""
    try:
        await conn.rollback()
    except BaseException as rollback_error:
        await conn.close()
        raise rollback_error from cause


@asynccontextmanager
async def sqlite_checkpoint_writer(saver: AsyncSqliteSaver) -> AsyncIterator[aiosqlite.Connection]:
    """Reserve the shared writer for direct SQL, including plain LangGraph savers."""
    await saver.setup()
    async with saver.lock:
        # Reserve the writer before running any statement. A timed-out DELETE
        # must not leave a read transaction on the gateway's shared connection.
        try:
            async with saver.conn.execute("BEGIN IMMEDIATE"):
                yield saver.conn
        except BaseException as exc:
            # A plain LangGraph saver has no rollback hook on its lock.
            if not isinstance(saver.lock, _SQLiteSaverLock):
                await await_drained(_rollback_or_close(saver.conn, exc))
            raise


async def drain_sqlite_write[T](write: Coroutine[Any, Any, T]) -> T:
    """Keep caller cancellation, including the cause if the write also failed."""
    failure = None

    async def run() -> T:
        nonlocal failure
        try:
            return await write
        except Exception as exc:
            failure = exc
            raise

    try:
        return await await_drained(run())
    except asyncio.CancelledError as cancelled:
        if failure is not None:
            # SQL errors can contain user data. Report only the type.
            logger.error("Cancelled SQLite checkpoint write failed (%s)", type(failure).__name__)
            raise cancelled from failure
        raise


class _SQLiteSaverLock(asyncio.Lock):
    """Roll back before LangGraph releases its shared connection to a peer."""

    def __init__(self, conn: aiosqlite.Connection) -> None:
        super().__init__()
        self._conn = conn

    async def __aexit__(self, exc_type, exc, tb) -> None:
        try:
            # A cancelled BEGIN may still be queued on the worker. Queue the
            # rollback behind it even if in_transaction is not true yet.
            if exc is not None and (isinstance(exc, asyncio.CancelledError) or self._conn.in_transaction):
                await await_drained(_rollback_or_close(self._conn, exc))
        finally:
            self.release()


class DrainedSqliteSaver(AsyncSqliteSaver):
    """Finish every checkpoint write before delivering a cancellation.

    The saver keeps one connection for the Gateway's lifetime and commits in a
    separate await after the statement. A cancellation between the two leaves
    the transaction open on that connection, and with it the write lock of the
    database file that runs, threads and users share, until the next checkpoint
    write commits.
    """

    def __init__(self, conn: aiosqlite.Connection, *, serde: SerializerProtocol | None = None) -> None:
        super().__init__(conn, serde=serde)
        # Catching errors around super().aput() would be too late: its lock
        # would already be available for a different thread to commit.
        self.lock = _SQLiteSaverLock(conn)

    @classmethod
    @asynccontextmanager
    async def from_conn_string(cls, conn_string: str) -> AsyncIterator[DrainedSqliteSaver]:
        async with aiosqlite.connect(conn_string, timeout=SQLITE_BUSY_SECONDS) as conn:
            yield cls(conn)

    async def aput(self, config: RunnableConfig, checkpoint: Checkpoint, metadata: CheckpointMetadata, new_versions: ChannelVersions) -> RunnableConfig:
        return await drain_sqlite_write(super().aput(config, checkpoint, metadata, new_versions))

    async def aput_writes(self, config: RunnableConfig, writes: Sequence[tuple[str, Any]], task_id: str, task_path: str = "") -> None:
        await drain_sqlite_write(super().aput_writes(config, writes, task_id, task_path))

    async def adelete_thread(self, thread_id: str) -> None:
        await drain_sqlite_write(super().adelete_thread(thread_id))
