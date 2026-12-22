"""Built-in and personal Agents behind the read-only product catalog."""

from __future__ import annotations

from unittest.mock import patch

import pytest
from _router_auth_helpers import make_authed_test_app
from fastapi.testclient import TestClient
from test_builtin_agents import _sample_config

import app.gateway.routers.agents as agents_router
from vassilflow.config.agents_api_config import AgentsApiConfig, get_agents_api_config, set_agents_api_config
from vassilflow.config.app_config import AppConfig, reset_app_config, set_app_config
from vassilflow.config.paths import Paths
from vassilflow.config.sandbox_config import SandboxConfig


@pytest.fixture
def client(tmp_path):
    paths = Paths(tmp_path)
    previous = AgentsApiConfig(**get_agents_api_config().model_dump())
    app = make_authed_test_app()
    app.include_router(agents_router.router)
    with (
        patch("vassilflow.config.agents_config.get_paths", return_value=paths),
        patch.object(agents_router, "get_paths", return_value=paths),
        patch.object(agents_router, "get_config", _sample_config),
    ):
        # Creating an agent resolves the agent store through get_app_config().
        # In a process that has loaded no config yet, that loads the
        # repository's config.yaml, whose agents_api section replaces the
        # setting below, so the result would depend on test order.
        set_app_config(AppConfig(sandbox=SandboxConfig(use="test")))
        set_agents_api_config(AgentsApiConfig(enabled=True))
        try:
            with TestClient(app) as test_client:
                yield test_client
        finally:
            set_agents_api_config(previous)
            reset_app_config()


def _catalog(client) -> dict:
    response = client.get("/api/agent-catalog")
    assert response.status_code == 200
    body = response.json()
    body["agents"] = {agent["name"]: agent for agent in body["agents"]}
    return body


def test_catalog_lists_both_origins_without_prompts(client, sample_builtin_registry):
    assert client.post("/api/agents", json={"name": "catalog-agent", "soul": "private prompt"}).status_code == 201

    body = _catalog(client)

    assert body["custom_agent_management_enabled"] is True
    assert {name: agent["product"]["origin"] for name, agent in body["agents"].items()} == {"sample": "builtin", "catalog-agent": "personal"}
    assert body["agents"]["catalog-agent"]["soul"] is None


def test_catalog_stays_readable_while_management_is_disabled(client, sample_builtin_registry):
    assert client.post("/api/agents", json={"name": "runtime-agent", "soul": "private"}).status_code == 201
    set_agents_api_config(AgentsApiConfig(enabled=False))

    body = _catalog(client)

    assert body["custom_agent_management_enabled"] is False
    assert body["agents"]["runtime-agent"]["product"]["management"] == {"can_edit": False, "can_delete": False}
    assert client.get("/api/agents/sample").json()["product"]["id"] == "builtin:sample"
    assert client.get("/api/agents/runtime-agent").status_code == 403


def test_personal_catalog_needs_no_app_config(client):
    def unavailable():
        raise AssertionError("config must not be read without built-in Agents")

    assert client.post("/api/agents", json={"name": "solo", "soul": "s"}).status_code == 201
    with patch.object(agents_router, "get_config", unavailable):
        assert list(_catalog(client)["agents"]) == ["solo"]
        assert [agent["name"] for agent in client.get("/api/agents").json()["agents"]] == ["solo"]


@pytest.mark.parametrize(("name", "read_status"), [("sample", 200), ("lead-agent", 404)])
def test_built_in_and_default_names_are_reserved(client, sample_builtin_registry, name, read_status):
    assert client.get("/api/agents/check", params={"name": name.title()}).json()["available"] is False
    assert client.post("/api/agents", json={"name": name, "soul": "shadow"}).status_code == 409
    assert client.get(f"/api/agents/{name}").status_code == read_status
    assert client.put(f"/api/agents/{name}", json={"description": "shadow"}).status_code == 403
    assert client.delete(f"/api/agents/{name}").status_code == 403
