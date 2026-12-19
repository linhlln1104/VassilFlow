"""One canonical Agent per run and per thread at the Gateway boundary."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import patch

import pytest
from fastapi import HTTPException
from langgraph.store.memory import InMemoryStore

from app.gateway.agent_binding import enforce_thread_agent_identity, resolve_run_agent_identity, sanitize_run_metadata, strip_policy_context_keys
from vassilflow.config.agent_contract import resolve_agent_identity
from vassilflow.config.app_config import AppConfig, reset_app_config, set_app_config
from vassilflow.persistence.engine import close_engine, get_session_factory, init_engine
from vassilflow.persistence.thread_meta import ThreadMetaRepository
from vassilflow.persistence.thread_meta.memory import MemoryThreadMetaStore


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def app_config():
    set_app_config(AppConfig.model_validate({"sandbox": {"use": "vassilflow.sandbox.local:LocalSandboxProvider"}}))
    yield
    reset_app_config()


def _body(assistant_id="lead_agent", **fields):
    return SimpleNamespace(assistant_id=assistant_id, config=fields.get("config"), context=fields.get("context"))


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        (_body(None), "lead_agent"),
        (_body("lead-agent"), "lead_agent"),
        (_body("Report_Agent"), "report-agent"),
        (_body(context={"agent_name": "writer"}), "writer"),
        (_body(config={"configurable": {"agent_name": "writer"}}), "writer"),
        (_body("writer", config={"context": {"agent_name": "Writer"}}), "writer"),
        # Bootstrap names the Agent to create; the lead agent runs.
        (_body(context={"agent_name": "new-one", "is_bootstrap": True}), "lead_agent"),
    ],
)
def test_run_request_resolves_to_one_agent(body, expected):
    assert resolve_run_agent_identity(body).assistant_id == expected


@pytest.mark.parametrize(
    ("body", "status_code"),
    [
        (_body("writer", context={"agent_name": "reader"}), 400),
        (_body("writer", config={"configurable": {"agent_name": "reader"}}), 400),
        (_body(context={"agent_name": "writer"}, config={"context": {"agent_name": "reader"}}), 400),
        (_body(context={"agent_name": 7}), 422),
        (_body("../escape"), 422),
    ],
)
def test_conflicting_or_invalid_agent_is_rejected(body, status_code):
    with pytest.raises(HTTPException) as exc_info:
        resolve_run_agent_identity(body)
    assert exc_info.value.status_code == status_code


def test_client_cannot_claim_runtime_policy():
    identity = resolve_agent_identity("writer")
    metadata = {"allowed_tools": ["bash"], "agent_allow_mcp_tools": True, "agent_name": "reader", "label": "kept"}
    assert sanitize_run_metadata(metadata, identity) == {"label": "kept"}
    assert sanitize_run_metadata({"agent_name": "writer"}, identity) == {"agent_name": "writer"}

    forged = {"agent_policy": {}, "capability_inputs": [{"trusted": False}], "agent_allowed_tools": ["bash"]}
    config = {"context": {**forged, "model_name": "m"}, "configurable": {**forged, "thread_id": "t"}}
    strip_policy_context_keys(config)
    assert config == {"context": {"model_name": "m"}, "configurable": {"thread_id": "t"}}


@pytest.fixture(params=["memory", "sqlite"])
async def new_store(request, tmp_path):
    if request.param == "memory":
        store = MemoryThreadMetaStore(InMemoryStore())
    else:
        await init_engine("sqlite", url=f"sqlite+aiosqlite:///{tmp_path / 'test.db'}", sqlite_dir=str(tmp_path))
        store = ThreadMetaRepository(get_session_factory())

    async def create(assistant_id=None, metadata=None):
        await store.create("t1", assistant_id=assistant_id, user_id="u1", metadata=metadata or {})
        return store

    yield create
    if request.param == "sqlite":
        await close_engine()


async def _stored_id(store):
    return (await store.get("t1", user_id=None))["assistant_id"]


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("stored", "metadata", "trusted"),
    [(None, {}, False), ("lead_agent", {"agent_name": "writer"}, False), ("lead_agent", {}, True)],
)
async def test_unbound_thread_takes_the_first_agent(new_store, stored, metadata, trusted):
    store = await new_store(stored, metadata)
    writer = resolve_agent_identity("writer")

    await enforce_thread_agent_identity(store, "t1", writer, bind=False, trusted_caller=trusted)
    assert await _stored_id(store) == stored
    await enforce_thread_agent_identity(store, "t1", writer, trusted_caller=trusted)
    assert await _stored_id(store) == "writer"


@pytest.mark.anyio
@pytest.mark.parametrize(("stored", "trusted"), [("lead_agent", False), ("reader", False), ("reader", True)])
async def test_bound_thread_rejects_another_agent(new_store, stored, trusted):
    store = await new_store(stored)
    with pytest.raises(HTTPException) as exc_info:
        await enforce_thread_agent_identity(store, "t1", resolve_agent_identity("writer"), trusted_caller=trusted)
    assert exc_info.value.status_code == 409
    assert await _stored_id(store) == stored


@pytest.mark.anyio
async def test_start_run_binds_the_thread_and_drops_forged_policy(app_config):
    from test_gateway_services import _make_start_run_persistence_context

    from app.gateway.services import start_run

    request, _run_store, thread_store = _make_start_run_persistence_context()
    await thread_store.create("thread-binding", user_id="u1", metadata={})
    request.state = SimpleNamespace(auth_source="session", user=SimpleNamespace(id="u1", system_role="user"))
    forged = {"agent_policy": {"allowed_tool_names": None}, "capability_inputs": [{"trusted": False}]}
    body = SimpleNamespace(
        assistant_id="lead_agent",
        input={"messages": [{"role": "human", "content": "hi"}]},
        metadata={"allowed_tools": ["bash"]},
        config={"context": dict(forged), "metadata": {"agent_data_access": ["thread_outputs"]}},
        context=None,
        on_disconnect="cancel",
        multitask_strategy="reject",
        stream_mode=None,
        stream_subgraphs=False,
        interrupt_before=None,
        interrupt_after=None,
    )
    captured = {}

    async def fake_run_agent(*args, **kwargs):
        captured.update(kwargs["config"])

    with patch("app.gateway.services.resolve_agent_factory", return_value=object()), patch("app.gateway.services.run_agent", side_effect=fake_run_agent):
        record = await start_run(body, "thread-binding", request)
        await record.task
        body.assistant_id = "writer"
        with pytest.raises(HTTPException) as exc_info:
            await start_run(body, "thread-binding", request)

    assert exc_info.value.status_code == 409
    assert not forged.keys() & (captured["context"].keys() | captured["configurable"].keys())
    assert not {"allowed_tools", "agent_data_access"} & captured["metadata"].keys()
    assert (await thread_store.get("thread-binding", user_id=None))["assistant_id"] == "lead_agent"
