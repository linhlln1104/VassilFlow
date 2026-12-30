"""API tests for per-agent model settings (issue #4336).

Exercises the ``/api/agents`` create/update handlers directly: the new
``model_settings`` / ``thinking_enabled`` / ``reasoning_effort`` fields
persist and round-trip, an omitted field is preserved on update, and an
unknown ``model`` is rejected before it reaches the runtime.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException

from app.gateway.routers import agents as router_module
from app.gateway.routers.agents import (
    AgentCreateRequest,
    AgentDraftRequest,
    AgentUpdateRequest,
    create_agent_endpoint,
    draft_agent,
    get_agent,
    update_agent,
)
from vassilflow.config.agents_api_config import load_agents_api_config_from_dict
from vassilflow.config.app_config import AppConfig, get_app_config, reset_app_config, set_app_config
from vassilflow.config.model_config import ModelConfig
from vassilflow.config.sandbox_config import SandboxConfig

pytestmark = pytest.mark.asyncio


@pytest.fixture
def _agent_env(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("VASSILFLOW_HOME", str(tmp_path))
    monkeypatch.setattr("vassilflow.config.paths._paths", None)
    load_agents_api_config_from_dict({"enabled": True})
    set_app_config(
        AppConfig(
            models=[ModelConfig(name="agent-model", display_name="Agent Model", description=None, use="langchain_openai:ChatOpenAI", model="agent-model")],
            sandbox=SandboxConfig(use="vassilflow.sandbox.local:LocalSandboxProvider"),
        )
    )
    try:
        yield
    finally:
        load_agents_api_config_from_dict({})
        reset_app_config()


async def test_create_persists_model_settings(_agent_env) -> None:
    resp = await create_agent_endpoint(
        AgentCreateRequest(
            name="researcher",
            model="agent-model",
            model_settings={"temperature": 0.2, "max_tokens": 12000},
            thinking_enabled=True,
            reasoning_effort="high",
            soul="You are a researcher.",
        )
    )
    assert resp.model == "agent-model"
    assert resp.model_settings is not None
    assert resp.model_settings.temperature == 0.2
    assert resp.model_settings.max_tokens == 12000
    assert resp.thinking_enabled is True
    assert resp.reasoning_effort == "high"

    # Reload through the read path to confirm it round-tripped to disk.
    fetched = await get_agent("researcher")
    assert fetched.model_settings is not None
    assert fetched.model_settings.temperature == 0.2
    assert fetched.reasoning_effort == "high"


async def test_create_rejects_unknown_model(_agent_env) -> None:
    with pytest.raises(HTTPException) as excinfo:
        await create_agent_endpoint(AgentCreateRequest(name="bad", model="ghost-model"))
    assert excinfo.value.status_code == 422


async def test_update_preserves_unset_model_settings(_agent_env) -> None:
    await create_agent_endpoint(
        AgentCreateRequest(
            name="researcher",
            model="agent-model",
            model_settings={"temperature": 0.2, "max_tokens": 12000},
            thinking_enabled=True,
        )
    )

    # Update only the description — model_settings / thinking must be preserved.
    resp = await update_agent("researcher", AgentUpdateRequest(description="updated"))
    assert resp.description == "updated"
    assert resp.model_settings is not None
    assert resp.model_settings.temperature == 0.2
    assert resp.thinking_enabled is True


async def test_update_changes_model_settings(_agent_env) -> None:
    await create_agent_endpoint(AgentCreateRequest(name="researcher", model="agent-model", model_settings={"temperature": 0.2}))

    resp = await update_agent(
        "researcher",
        AgentUpdateRequest(model_settings={"temperature": 0.9, "max_tokens": 2048}),
    )
    assert resp.model_settings is not None
    assert resp.model_settings.temperature == 0.9
    assert resp.model_settings.max_tokens == 2048


async def test_update_model_settings_merges_omitted_subfields(_agent_env) -> None:
    await create_agent_endpoint(
        AgentCreateRequest(
            name="researcher",
            model="agent-model",
            model_settings={"temperature": 0.2, "max_tokens": 12000},
        )
    )

    resp = await update_agent("researcher", AgentUpdateRequest(model_settings={"temperature": 0.9}))

    assert resp.model_settings is not None
    assert resp.model_settings.temperature == 0.9
    assert resp.model_settings.max_tokens == 12000


async def test_update_model_settings_null_subfield_clears_only_that_subfield(_agent_env) -> None:
    await create_agent_endpoint(
        AgentCreateRequest(
            name="researcher",
            model="agent-model",
            model_settings={"temperature": 0.2, "max_tokens": 12000},
        )
    )

    resp = await update_agent("researcher", AgentUpdateRequest(model_settings={"max_tokens": None}))

    assert resp.model_settings is not None
    assert resp.model_settings.temperature == 0.2
    assert resp.model_settings.max_tokens is None


async def test_update_rejects_unknown_model(_agent_env) -> None:
    await create_agent_endpoint(AgentCreateRequest(name="researcher", model="agent-model"))
    with pytest.raises(HTTPException) as excinfo:
        await update_agent("researcher", AgentUpdateRequest(model="ghost-model"))
    assert excinfo.value.status_code == 422


async def test_allowed_subagents_round_trip_and_explicit_null_clears(_agent_env) -> None:
    created = await create_agent_endpoint(AgentCreateRequest(name="delegator", allowed_subagents=["planner"]))
    assert created.allowed_subagents == ["planner"]

    denied = await update_agent("delegator", AgentUpdateRequest(allowed_subagents=[]))
    assert denied.allowed_subagents == []

    unrestricted = await update_agent("delegator", AgentUpdateRequest(allowed_subagents=None))
    assert unrestricted.allowed_subagents is None


async def test_plugin_selection_persists_empty_omitted_and_null(_agent_env):
    created = await create_agent_endpoint(AgentCreateRequest(name="selected", mcp_plugins=["stable-installation"], skills=["research"]))
    assert created.mcp_plugins == ["stable-installation"]
    fetched = await get_agent("selected")
    assert fetched.mcp_plugins == ["stable-installation"]
    assert (await update_agent("selected", AgentUpdateRequest(description="changed"))).mcp_plugins == ["stable-installation"]
    assert (await update_agent("selected", AgentUpdateRequest(mcp_plugins=[]))).mcp_plugins == []
    assert (await get_agent("selected")).mcp_plugins == []
    cleared = await update_agent("selected", AgentUpdateRequest(mcp_plugins=None))
    assert cleared.mcp_plugins is None
    assert cleared.skills == ["research"]


async def test_a_draft_fills_the_form_and_saves_nothing(_agent_env, monkeypatch) -> None:
    answer = '```json\n{"display_name": "Kiểm thử", "description": "Viết và chạy test.\\nKhông sửa mã.", "instructions": "## Việc\\nChạy test."}\n```'
    call = AsyncMock(return_value=SimpleNamespace(text=answer))
    monkeypatch.setattr(router_module, "run_oneshot_llm_detailed", call)
    monkeypatch.setattr(router_module, "get_current_user_from_request", AsyncMock(return_value=SimpleNamespace()))
    monkeypatch.setattr(router_module, "authorize_model_use", lambda *_args, **_kwargs: None)

    async def draft(**body):
        return await draft_agent.__wrapped__(AgentDraftRequest(**body), request=SimpleNamespace(), config=get_app_config())

    drafted = await draft(text="Người chạy test", model_name="agent-model")
    assert (drafted.display_name, drafted.description, drafted.soul) == ("Kiểm thử", "Viết và chạy test. Không sửa mã.", "## Việc\nChạy test.")
    assert call.await_args.kwargs["model_name"] == "agent-model" and "Người chạy test" in call.await_args.kwargs["user_content"]
    assert router_module.get_agent_store().list(user_id=router_module.get_effective_user_id()) == []

    for body, answer, status in [({"text": "x", "model_name": "ghost"}, answer, 422), ({"text": "  "}, answer, 422), ({"text": "x"}, "Sure!", 503), ({"text": "x"}, '{"display_name": "Only a name"}', 503)]:
        call.return_value = SimpleNamespace(text=answer)
        with pytest.raises(HTTPException) as excinfo:
            await draft(**body)
        assert excinfo.value.status_code == status
