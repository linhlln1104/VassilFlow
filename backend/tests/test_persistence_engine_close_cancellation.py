import asyncio
import sqlite3
import threading

import pytest
from sqlalchemy import event, text

from vassilflow.persistence import engine as engine_mod


class _BlockingEngine:
    def __init__(self) -> None:
        self.dispose_started = asyncio.Event()
        self.allow_dispose = asyncio.Event()
        self.dispose_finished = asyncio.Event()

    async def dispose(self) -> None:
        self.dispose_started.set()
        await self.allow_dispose.wait()
        self.dispose_finished.set()


@pytest.mark.asyncio
async def test_close_engine_drains_dispose_across_repeated_cancellation() -> None:
    fake_engine = _BlockingEngine()
    fake_factory = object()
    previous_engine = engine_mod._engine
    previous_factory = engine_mod._session_factory
    task: asyncio.Task[None] | None = None

    try:
        engine_mod._engine = fake_engine
        engine_mod._session_factory = fake_factory
        task = asyncio.create_task(engine_mod.close_engine())
        await asyncio.wait_for(fake_engine.dispose_started.wait(), timeout=1)

        task.cancel()
        for _ in range(5):
            await asyncio.sleep(0)
        assert not task.done(), "engine teardown returned before dispose finished"
        assert engine_mod._engine is fake_engine
        assert engine_mod._session_factory is fake_factory

        task.cancel()
        for _ in range(5):
            await asyncio.sleep(0)
        assert not task.done(), "repeated cancellation interrupted engine dispose"

        fake_engine.allow_dispose.set()
        with pytest.raises(asyncio.CancelledError):
            await task

        assert fake_engine.dispose_finished.is_set()
        assert engine_mod._engine is None
        assert engine_mod._session_factory is None
    finally:
        fake_engine.allow_dispose.set()
        if task is not None and not task.done():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        engine_mod._engine = previous_engine
        engine_mod._session_factory = previous_factory


@pytest.mark.asyncio
async def test_close_engine_preserves_replacement_globals() -> None:
    closing_engine = _BlockingEngine()
    closing_factory = object()
    replacement_engine = _BlockingEngine()
    replacement_factory = object()
    previous_engine = engine_mod._engine
    previous_factory = engine_mod._session_factory
    task: asyncio.Task[None] | None = None

    try:
        engine_mod._engine = closing_engine
        engine_mod._session_factory = closing_factory
        task = asyncio.create_task(engine_mod.close_engine())
        await asyncio.wait_for(closing_engine.dispose_started.wait(), timeout=1)

        engine_mod._engine = replacement_engine
        engine_mod._session_factory = replacement_factory
        closing_engine.allow_dispose.set()
        await task

        assert closing_engine.dispose_finished.is_set()
        assert engine_mod._engine is replacement_engine
        assert engine_mod._session_factory is replacement_factory
    finally:
        closing_engine.allow_dispose.set()
        if task is not None and not task.done():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        engine_mod._engine = previous_engine
        engine_mod._session_factory = previous_factory


async def _cancel_statement(task: asyncio.Task[None], *, repeat: bool) -> None:
    """Deliver the second cancellation during invalidation with the worker still in SQLite."""
    invalidating = asyncio.Event()

    @event.listens_for(engine_mod.get_engine().sync_engine, "handle_error")
    def on_error(context):
        if isinstance(context.original_exception, asyncio.CancelledError):
            invalidating.set()

    assert task.cancel()
    await asyncio.wait_for(invalidating.wait(), timeout=10)
    if repeat:
        assert task.cancel()
        await asyncio.sleep(0)
    assert not task.done()


@pytest.mark.asyncio
@pytest.mark.parametrize(("repeat_cancel", "close_fails"), [(False, False), (True, False), (True, True)], ids=["once", "twice", "close-error"])
async def test_cancelled_sqlite_transaction_releases_the_write_lock(tmp_path, repeat_cancel, close_fails, monkeypatch, caplog) -> None:
    """Keep the cancelled cursor alive while verifying both rollback and immediate lock release."""
    path = tmp_path / "vassilflow.db"
    await engine_mod.init_engine("sqlite", url=f"sqlite+aiosqlite:///{path.as_posix()}", sqlite_dir=str(tmp_path))
    entered = asyncio.Event()
    release = threading.Event()
    loop = asyncio.get_running_loop()
    failure = sqlite3.OperationalError("driver failed on close")

    def hold() -> int:
        loop.call_soon_threadsafe(entered.set)
        assert release.wait(timeout=20)
        return 1

    async def write() -> None:
        async with engine_mod.get_session_factory()() as session:
            await session.execute(text("CREATE TABLE probe (value INTEGER)"))
            await session.commit()
            await session.execute(text("INSERT INTO probe VALUES (1)"))
            connection = await session.connection()
            raw = await connection.get_raw_connection()
            driver = raw.driver_connection
            if close_fails:
                close = driver.close

                async def fail_once():
                    monkeypatch.setattr(driver, "close", close)
                    await close()
                    raise failure

                monkeypatch.setattr(driver, "close", fail_once)
            await driver.create_function("hold", 0, hold)
            await session.execute(text("SELECT hold()"))
            await session.commit()

    task = asyncio.create_task(write())
    try:
        await asyncio.wait_for(entered.wait(), timeout=10)
        await _cancel_statement(task, repeat=repeat_cancel)
        release.set()
        # Keep the cancelled task: its traceback is what holds the cursor.
        outcome = await asyncio.gather(task, return_exceptions=True)
        assert isinstance(outcome[0], asyncio.CancelledError)
        if close_fails:
            assert any(record.exc_info and record.exc_info[1] is failure for record in caplog.records)

        def write_elsewhere() -> None:
            connection = sqlite3.connect(path, timeout=0)
            try:
                connection.execute("INSERT INTO probe VALUES (2)")
                assert connection.execute("SELECT value FROM probe").fetchall() == [(2,)]
                connection.commit()
            finally:
                connection.close()

        await asyncio.to_thread(write_elsewhere)
    finally:
        release.set()
        await asyncio.gather(task, return_exceptions=True)
        await engine_mod.close_engine()


@pytest.mark.asyncio
async def test_close_engine_finishes_after_a_busy_statement_is_cancelled_twice(tmp_path) -> None:
    """SQLAlchemy can return a connection to the pool whose worker thread it already stopped."""
    path = tmp_path / "vassilflow.db"
    await engine_mod.init_engine("sqlite", url=f"sqlite+aiosqlite:///{path.as_posix()}", sqlite_dir=str(tmp_path))
    blocker = sqlite3.connect(path, isolation_level=None)
    busy = asyncio.Event()
    loop = asyncio.get_running_loop()
    task = None

    def on_statement(statement: str) -> None:
        if statement.startswith("INSERT INTO probe"):
            loop.call_soon_threadsafe(busy.set)

    try:
        async with engine_mod.get_session_factory()() as session:
            await session.execute(text("CREATE TABLE probe (value INTEGER)"))
            await session.commit()
        blocker.execute("BEGIN IMMEDIATE")

        async def write() -> None:
            async with engine_mod.get_session_factory()() as session:
                connection = await session.connection()
                raw = await connection.get_raw_connection()
                await raw.driver_connection.set_trace_callback(on_statement)
                await session.execute(text("INSERT INTO probe VALUES (1)"))

        task = asyncio.create_task(write())
        await asyncio.wait_for(busy.wait(), timeout=10)
        await _cancel_statement(task, repeat=True)
        blocker.execute("ROLLBACK")
        outcome = await asyncio.gather(task, return_exceptions=True)
        assert isinstance(outcome[0], asyncio.CancelledError)

        await asyncio.wait_for(write(), timeout=10)
    finally:
        blocker.close()
        if task is not None:
            await asyncio.gather(task, return_exceptions=True)
        closing = asyncio.create_task(engine_mod.close_engine())
        done, _ = await asyncio.wait({closing}, timeout=20)
        if not done:
            engine_mod._engine = engine_mod._session_factory = None
            pytest.fail("close_engine() waits for a worker thread that has already stopped")
        await closing
