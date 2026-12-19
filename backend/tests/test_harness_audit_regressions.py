"""Offline regressions for run finalization, budget and memory isolation."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.tools import tool
from langgraph.checkpoint.base import empty_checkpoint
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.runtime import Runtime

from vassilflow.agents.factory import create_vassilflow_agent
from vassilflow.agents.middlewares.memory_middleware import MemoryMiddleware
from vassilflow.agents.middlewares.token_budget_middleware import TokenBudgetMiddleware
from vassilflow.config.memory_config import MemoryConfig
from vassilflow.config.token_budget_config import TokenBudgetConfig
from vassilflow.runtime.runs.manager import RunManager
from vassilflow.runtime.runs.store.memory import MemoryRunStore
from vassilflow.runtime.runs.worker import RunContext, run_agent


def _bridge():
    return SimpleNamespace(publish=AsyncMock(), publish_end=AsyncMock(), cleanup=AsyncMock())


@pytest.mark.anyio
async def test_history_fetches_enough_distinct_persisted_runs():
    store = MemoryRunStore()
    await store.put("old-process", thread_id="thread", status="success", created_at="2000-01-01T00:00:00+00:00")
    manager = RunManager(store=store)
    first = await manager.create("thread")
    second = await manager.create("thread")

    records = await manager.list_by_thread("thread", limit=3)

    assert len(records) == 3
    assert {record.run_id for record in records} == {first.run_id, second.run_id, "old-process"}
    assert records[-1].run_id == "old-process"
    assert next(record for record in records if record.run_id == first.run_id) is first


@pytest.mark.anyio
async def test_cancel_during_snapshot_read_preserves_existing_checkpoint():
    reading = asyncio.Event()

    class SlowSnapshotSaver(InMemorySaver):
        async def aget_tuple(self, config):
            reading.set()
            await asyncio.Event().wait()

    saver = SlowSnapshotSaver()
    config = {"configurable": {"thread_id": "thread", "checkpoint_ns": ""}}
    original = empty_checkpoint()
    original["channel_values"] = {"messages": ["preserve me"]}
    original["channel_versions"] = {"messages": 1}
    saver.put(config, original, {"step": 1}, {"messages": 1})
    manager = RunManager()
    record = await manager.create_or_reject("thread")
    record.task = asyncio.create_task(run_agent(_bridge(), manager, record, ctx=RunContext(checkpointer=saver), agent_factory=AsyncMock(), graph_input={}, config=config))
    await asyncio.wait_for(reading.wait(), 1)
    await manager.cancel(record.run_id, action="rollback")
    await asyncio.wait_for(record.task, 1)

    restored = saver.get_tuple(config)
    assert restored is not None
    assert restored.checkpoint["channel_values"]["messages"] == ["preserve me"]


class _LocalModel(FakeMessagesListChatModel):
    def bind_tools(self, tools, **kwargs):
        return self


def _answer(tokens, **kwargs):
    return AIMessage(content="answer", usage_metadata={"input_tokens": tokens, "output_tokens": 0, "total_tokens": tokens}, **kwargs)


@pytest.mark.anyio
async def test_budget_excludes_history_in_concurrent_invocations_without_runtime_run_id():
    budget = TokenBudgetMiddleware(TokenBudgetConfig(enabled=True, max_tokens=1000))
    graph = create_vassilflow_agent(model=_LocalModel(responses=[_answer(600)]), middleware=[budget])

    results = await asyncio.gather(*(graph.ainvoke({"messages": [_answer(previous, id=f"old-{previous}"), HumanMessage(content="New turn")]}) for previous in (5000, 7000)))

    assert all(result["messages"][-1].text == "answer" for result in results)
    assert not budget._cumulative_usage
    assert not budget._seen_messages
    assert not budget._pending_warnings
    assert not budget._warned
    assert all("_token_budget_run_id" not in result for result in results)


@pytest.mark.anyio
async def test_budget_warning_survives_runtime_wrapper_changes():
    captured = []

    class CapturingModel(_LocalModel):
        async def _agenerate(self, messages, **kwargs):
            captured.append(list(messages))
            return await super()._agenerate(messages, **kwargs)

    @tool
    async def local_lookup() -> str:
        """Return offline evidence."""
        return "evidence"

    budget = TokenBudgetMiddleware(TokenBudgetConfig(enabled=True, max_tokens=1000, warn_threshold=0.8))
    graph = create_vassilflow_agent(model=CapturingModel(responses=[_answer(850, tool_calls=[{"name": "local_lookup", "args": {}, "id": "lookup"}]), _answer(100)]), tools=[local_lookup], middleware=[budget])
    result = await graph.ainvoke({"messages": [HumanMessage(content="Look up evidence")]})

    assert len(captured) == 2
    assert any(message.name == "budget_warning" and "850" in message.text for message in captured[1])
    assert "EXCEEDED" not in result["messages"][-1].text
    assert not budget._cumulative_usage


@pytest.mark.no_auto_user
def test_memory_middleware_queues_authoritative_runtime_owner():
    manager = MagicMock()
    middleware = MemoryMiddleware(memory_config=MemoryConfig(enabled=True))
    state = {"messages": [HumanMessage(content="Remember this preference."), AIMessage(content="Remembered.")]}
    with patch("vassilflow.agents.middlewares.memory_middleware.get_memory_manager", return_value=manager):
        for owner in ("alice", "bob"):
            middleware.after_agent(state, Runtime(context={"thread_id": "same-thread", "user_id": owner}))

    assert [call.kwargs["user_id"] for call in manager.add.call_args_list] == ["alice", "bob"]
