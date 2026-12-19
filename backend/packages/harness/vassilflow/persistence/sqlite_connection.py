"""SQLite connections that stay usable when the task using them is cancelled."""

from __future__ import annotations

import asyncio
import sqlite3
from functools import partial
from typing import Any

import aiosqlite


class RollbackOnCloseConnection(sqlite3.Connection):
    """End the open transaction before closing.

    ``sqlite3`` closes through ``sqlite3_close_v2``: while a cursor is still
    referenced, the handle outlives ``close()`` together with its transaction.
    Cancelling a task during a statement leaves such a cursor in a reference
    cycle, so without the rollback every other writer gets ``database is
    locked`` until the garbage collector happens to run.
    """

    def close(self) -> None:
        try:
            if self.in_transaction:
                self.rollback()
        finally:
            super().close()


class StopOnceConnection(aiosqlite.Connection):
    """Never wait for a worker thread that was already told to stop.

    SQLAlchemy stops the thread when a second cancellation interrupts the close
    of a cancelled statement, and the pool can still hold that connection.
    Closing it again queues a request the finished thread never answers, which
    hangs ``engine.dispose()`` and with it the Gateway shutdown.
    """

    _stop_requested = False

    def stop(self) -> asyncio.Future | None:
        if self._stop_requested:
            return None
        self._stop_requested = True
        return super().stop()


def connect_sqlite(database: str, **kwargs: Any) -> aiosqlite.Connection:
    """Open a connection for SQLAlchemy's ``async_creator_fn`` connect argument."""
    connection = StopOnceConnection(partial(sqlite3.connect, database, factory=RollbackOnCloseConnection, **kwargs), iter_chunk_size=64)
    # SQLAlchemy marks the worker thread as a daemon only on connections it
    # creates itself; a non-daemon thread would keep the process alive.
    getattr(connection, "_thread", connection).daemon = True
    return connection
