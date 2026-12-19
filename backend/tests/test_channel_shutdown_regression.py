"""The channel manager owns and drains its dispatched handlers."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.channels.store import JsonChannelStore


@pytest.mark.anyio
async def test_service_waits_for_handler_drain_before_stopping_transports(tmp_path, monkeypatch):
    from app.channels.service import ChannelService

    monkeypatch.setattr("app.channels.service.ChannelStore", lambda: JsonChannelStore(path=tmp_path / "channels.json"))
    service = ChannelService({})
    draining, release = asyncio.Event(), asyncio.Event()
    calls = []

    async def drain():
        draining.set()
        await release.wait()
        calls.append("drained")

    async def stop_channel():
        calls.append("transport stopped")

    service.manager.stop = AsyncMock(side_effect=drain)
    transport = SimpleNamespace(stop=AsyncMock(side_effect=stop_channel))
    service._channels["test"] = transport
    service._running = True
    shutdown = asyncio.create_task(service.stop())
    try:
        await draining.wait()
        transport.stop.assert_not_awaited()
        release.set()
        await shutdown
        assert calls == ["drained", "transport stopped"]
        assert not service._channels
    finally:
        release.set()
        await shutdown
