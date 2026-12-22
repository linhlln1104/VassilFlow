from __future__ import annotations

import asyncio
import contextvars
import io
import threading
import tracemalloc

import pytest

from vassilflow.sandbox.local.local_sandbox import LocalSandbox, PathMapping
from vassilflow.utils.file_io import _READ_CHUNK_BYTES, read_at_most, run_file_io


class _ShortReads(io.BytesIO):
    """A raw stream may return fewer bytes than asked for before its end."""

    def read(self, size: int = -1) -> bytes:
        return super().read(min(size, 1000))


@pytest.mark.parametrize("stream", [io.BytesIO, _ShortReads])
@pytest.mark.parametrize("size", [0, 1, 1000, _READ_CHUNK_BYTES, _READ_CHUNK_BYTES * 2 + 7])
def test_read_at_most_returns_the_bytes_up_to_the_cap(stream, size) -> None:
    data = bytes(range(256)) * (size // 256 + 1)
    assert read_at_most(stream(data[:size]), size + 1) == data[:size]
    assert read_at_most(stream(data), size) == data[:size]


def test_a_small_file_does_not_cost_the_memory_of_the_download_limit(tmp_path) -> None:
    (tmp_path / "small.csv").write_text("id,name\n1,A\n", encoding="utf-8")
    sandbox = LocalSandbox("t", path_mappings=[PathMapping(container_path="/mnt/user-data", local_path=str(tmp_path))])
    for read in (sandbox.read_file, sandbox.download_file):
        read("/mnt/user-data/small.csv")
        tracemalloc.start()
        try:
            read("/mnt/user-data/small.csv")
            peak = tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()
        assert peak < 2 * 1024 * 1024


@pytest.mark.anyio
async def test_run_file_io_propagates_contextvars_to_worker() -> None:
    marker: contextvars.ContextVar[str] = contextvars.ContextVar("marker", default="missing")
    marker.set("owner-1")

    def read_marker() -> tuple[str, str]:
        return marker.get(), threading.current_thread().name

    value, thread_name = await run_file_io(read_marker)

    assert value == "owner-1"
    assert thread_name.startswith("file-io")


@pytest.mark.anyio
async def test_run_file_io_passes_args_and_kwargs() -> None:
    def join_values(prefix: str, *, suffix: str) -> str:
        return f"{prefix}:{suffix}"

    assert await run_file_io(join_values, "left", suffix="right") == "left:right"


@pytest.mark.anyio
async def test_await_drained_completes_inner_work_before_cancelling() -> None:
    """Cancellation waits for the inner coroutine: the worker's effect lands
    BEFORE the CancelledError unwinds (the locked-transaction invariant)."""
    from vassilflow.utils.file_io import await_drained

    started = threading.Event()
    finish = threading.Event()
    completed = False

    async def inner() -> str:
        nonlocal completed
        await asyncio.to_thread(lambda: (started.set(), finish.wait(5)))
        completed = True
        return "done"

    task = asyncio.create_task(await_drained(inner()))
    await asyncio.to_thread(started.wait, 5)
    task.cancel()
    await asyncio.sleep(0.1)
    # Still draining: the cancellation has not unwound past the inner work.
    assert not task.done()
    finish.set()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert completed


@pytest.mark.anyio
async def test_await_drained_passes_through_results_and_errors() -> None:
    from vassilflow.utils.file_io import await_drained

    assert await await_drained(asyncio.sleep(0, result=42)) == 42

    async def boom() -> None:
        raise ValueError("inner failure")

    with pytest.raises(ValueError, match="inner failure"):
        await await_drained(boom())
