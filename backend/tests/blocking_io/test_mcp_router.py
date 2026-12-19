"""Saving MCP servers must not read or write files on the event loop."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.gateway.routers import mcp as mcp_router
from vassilflow.config.extensions_config import reset_extensions_config

pytestmark = pytest.mark.asyncio


async def test_server_changes_do_not_block_event_loop(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "extensions_config.json"
    await asyncio.to_thread(path.write_text, json.dumps({"mcpServers": {}}), encoding="utf-8")
    monkeypatch.setenv("VASSILFLOW_EXTENSIONS_CONFIG_PATH", str(path))
    monkeypatch.setattr(mcp_router, "reset_mcp_tools_cache", lambda: None)
    reset_extensions_config()
    request = SimpleNamespace(state=SimpleNamespace(user=SimpleNamespace(id="user-1", system_role="admin")))
    server = mcp_router.McpServerConfigResponse(command="npx")
    try:
        await mcp_router.add_mcp_servers(request, mcp_router.McpConfigUpdateRequest(mcp_servers={"docs": server}))
        await mcp_router.replace_mcp_server(request, mcp_router.McpServerUpdateRequest(server_name="docs", server=server))
        assert list((await mcp_router.get_mcp_configuration(request)).mcp_servers) == ["docs"]
        assert (await mcp_router.delete_mcp_server(request, "docs")).mcp_servers == {}
    finally:
        reset_extensions_config()
