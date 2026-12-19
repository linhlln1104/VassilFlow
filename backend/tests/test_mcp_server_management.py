"""Adding, replacing and deleting single MCP servers over HTTP."""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.gateway.routers import mcp as mcp_router
from vassilflow.config import extensions_config
from vassilflow.config.extensions_config import McpServerConfig, get_extensions_config, reset_extensions_config, update_extensions_file

GITHUB = {
    "enabled": True,
    "type": "stdio",
    "command": "npx",
    "args": ["-y", "server-github", "$MCP_TEST_ARG"],
    "env": {"GITHUB_TOKEN": "$MCP_TEST_TOKEN"},
    "tools": {"search": {"routing": {"priority": 100}}},
    "customNote": "kept",
}


@pytest.fixture
def env(tmp_path, monkeypatch):
    path = tmp_path / "extensions_config.json"
    path.write_text(
        json.dumps({"mcpServers": {"github": GITHUB}, "skills": {"public:a": {"enabled": False}}, "mcpInterceptors": ["pkg:build"]}),
        encoding="utf-8",
    )
    monkeypatch.setenv("VASSILFLOW_EXTENSIONS_CONFIG_PATH", str(path))
    monkeypatch.setenv("MCP_TEST_TOKEN", "real-token")
    monkeypatch.setenv("MCP_TEST_ARG", "real-arg")
    resets = []
    monkeypatch.setattr(mcp_router, "reset_mcp_tools_cache", lambda: resets.append(True))
    reset_extensions_config()

    app = FastAPI()
    role = SimpleNamespace(value="admin")

    @app.middleware("http")
    async def sign_in(request, call_next):
        request.state.user = SimpleNamespace(id="user-1", system_role=role.value)
        return await call_next(request)

    app.include_router(mcp_router.router)
    with TestClient(app) as client:
        yield SimpleNamespace(client=client, role=role, resets=resets, path=path, stored=lambda: json.loads(path.read_text(encoding="utf-8")))
    reset_extensions_config()


def _servers(response):
    assert response.status_code < 300, response.text
    return response.json()["mcp_servers"]


def test_listing_shows_the_file_as_written_with_secrets_masked(env):
    server = _servers(env.client.get("/api/mcp/config"))["github"]
    assert server["args"] == GITHUB["args"]
    assert server["env"] == {"GITHUB_TOKEN": "***"}
    assert server["tools"] == GITHUB["tools"]
    assert "headers" not in server
    assert server["description"] == ""


def test_toggling_a_listed_server_changes_nothing_else(env):
    server = _servers(env.client.get("/api/mcp/config"))["github"]
    before = env.stored()

    response = env.client.put("/api/mcp/config/server", json={"server_name": "github", "server": {**server, "enabled": False}})

    assert _servers(response)["github"]["enabled"] is False
    before["mcpServers"]["github"]["enabled"] = False
    assert env.stored() == before
    assert env.resets == [True]
    assert get_extensions_config().mcp_servers["github"].env == {"GITHUB_TOKEN": "real-token"}


def test_replacing_removes_fields_left_out(env):
    response = env.client.put("/api/mcp/config/server", json={"server_name": "github", "server": {"command": "uvx", "args": ["other"]}})
    assert _servers(response)["github"]["command"] == "uvx"
    assert env.stored()["mcpServers"]["github"] == {"customNote": "kept", "enabled": True, "type": "stdio", "command": "uvx", "args": ["other"]}


def test_adding_keeps_existing_servers_and_accepts_a_bare_url(env):
    before = env.stored()
    response = env.client.post("/api/mcp/config/servers", json={"mcp_servers": {"docs": {"url": "https://mcp.test/mcp", "headers": {"X-Key": "secret"}}}})
    assert response.status_code == 201
    assert _servers(response)["docs"]["headers"] == {"X-Key": "***"}
    before["mcpServers"]["docs"] = {"enabled": True, "type": "http", "url": "https://mcp.test/mcp", "headers": {"X-Key": "secret"}}
    assert env.stored() == before


@pytest.mark.parametrize(
    ("servers", "status", "reason"),
    [
        ({"github": {"command": "npx"}}, 409, "already exists"),
        ({"my server": {"command": "npx"}}, 400, "not valid"),
        ({"x": {"command": "bash"}}, 400, "disallowed stdio command"),
        ({"x": {"enabled": False, "command": "npx -y pkg"}}, 400, "single executable name"),
        ({"x": {"type": "http"}}, 400, "requires an http"),
        ({"x": {"type": "http", "url": "file:///etc/passwd"}}, 400, "requires an http"),
        ({"x": {"type": "carrier-pigeon", "url": "https://mcp.test"}}, 400, "unsupported type"),
        ({"x": {"command": "npx", "env": {"KEY": "***"}}}, 400, "masked value"),
        ({}, 400, "at least one"),
    ],
)
def test_adding_rejects_unusable_definitions(env, servers, status, reason):
    before = env.path.read_bytes()
    response = env.client.post("/api/mcp/config/servers", json={"mcp_servers": servers})
    assert response.status_code == status
    assert reason in response.json()["detail"]
    assert env.path.read_bytes() == before
    assert env.resets == []


def test_allowlist_applies_once_a_server_is_enabled(env):
    server = {"enabled": False, "command": "bash"}
    assert env.client.post("/api/mcp/config/servers", json={"mcp_servers": {"local": server}}).status_code == 201
    response = env.client.put("/api/mcp/config/server", json={"server_name": "local", "server": {**server, "enabled": True}})
    assert response.status_code == 400
    assert env.stored()["mcpServers"]["local"]["enabled"] is False


def test_deleting_removes_only_the_named_server(env):
    assert _servers(env.client.delete("/api/mcp/config/servers/github")) == {}
    assert env.stored() == {"mcpServers": {}, "skills": {"public:a": {"enabled": False}}, "mcpInterceptors": ["pkg:build"]}
    assert env.client.delete("/api/mcp/config/servers/github").status_code == 404
    assert env.client.put("/api/mcp/config/server", json={"server_name": "github", "server": {"command": "npx"}}).status_code == 404


def test_names_with_slashes_can_be_deleted(env):
    update_extensions_file(lambda document: document["mcpServers"].update({"a/b": {"command": "npx"}}))
    assert "a/b" not in _servers(env.client.delete("/api/mcp/config/servers/a%2Fb"))


def test_changes_require_an_admin(env):
    env.role.value = "user"
    assert env.client.post("/api/mcp/config/servers", json={"mcp_servers": {"x": {"command": "npx"}}}).status_code == 403
    assert env.client.put("/api/mcp/config/server", json={"server_name": "github", "server": {"command": "npx"}}).status_code == 403
    assert env.client.delete("/api/mcp/config/servers/github").status_code == 403


def test_oauth_parameters_are_masked_and_restored(env):
    oauth = {"token_url": "https://auth.test/token", "client_secret": "cs", "extra_token_params": {"assertion": "jwt"}}
    added = env.client.post("/api/mcp/config/servers", json={"mcp_servers": {"docs": {"url": "https://mcp.test", "oauth": oauth}}})
    shown = _servers(added)["docs"]
    assert shown["oauth"]["client_secret"] is None
    assert shown["oauth"]["extra_token_params"] == {"assertion": "***"}

    env.client.put("/api/mcp/config/server", json={"server_name": "docs", "server": shown})

    stored = env.stored()["mcpServers"]["docs"]["oauth"]
    assert stored["client_secret"] == "cs"
    assert stored["extra_token_params"] == {"assertion": "jwt"}


def test_a_file_that_would_not_load_is_left_alone(env):
    before = env.path.read_bytes()
    with pytest.raises(ValueError):
        update_extensions_file(lambda document: document["mcpServers"].update({"x": {"args": "not a list"}}))
    assert env.path.read_bytes() == before


def test_the_first_server_creates_the_file(env, monkeypatch, tmp_path):
    monkeypatch.setattr(extensions_config.ExtensionsConfig, "resolve_config_path", classmethod(lambda cls, config_path=None: extensions_config.Path(config_path) if config_path else None))
    monkeypatch.setattr(extensions_config, "project_root", lambda: tmp_path / "project")
    (tmp_path / "project").mkdir()

    update_extensions_file(lambda document: document.setdefault("mcpServers", {}).update({"x": {"command": "npx"}}))

    assert json.loads((tmp_path / "project" / "extensions_config.json").read_text(encoding="utf-8")) == {"mcpServers": {"x": {"command": "npx"}}}


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        ({"url": "https://mcp.test"}, "http"),
        ({"transport": "streamable-http", "url": "https://mcp.test"}, "http"),
        ({"type": "streamableHttp", "url": "https://mcp.test"}, "http"),
        ({"type": "sse", "url": "https://mcp.test"}, "sse"),
        ({"command": "npx"}, "stdio"),
    ],
)
def test_transport_spellings(data, expected):
    assert McpServerConfig(**data).type == expected
