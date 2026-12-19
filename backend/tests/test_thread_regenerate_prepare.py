from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from langchain_core.messages import AIMessage, HumanMessage

from vassilflow.runtime import RunStatus
from vassilflow.utils.messages import ORIGINAL_USER_CONTENT_KEY, message_to_text


def _checkpoint(checkpoint_id: str, messages: list[object]):
    return SimpleNamespace(
        config={
            "configurable": {
                "thread_id": "thread-1",
                "checkpoint_ns": "",
                "checkpoint_id": checkpoint_id,
                "checkpoint_map": None,
            }
        },
        checkpoint={"channel_values": {"messages": messages}},
    )


class FakeCheckpointer:
    def __init__(self, history, *, latest=None):
        self.history = history
        self.latest = latest
        self.alist_limits = []

    async def aget_tuple(self, config):
        checkpoint_id = config.get("configurable", {}).get("checkpoint_id")
        if checkpoint_id:
            return next((item for item in self.history if item.config["configurable"]["checkpoint_id"] == checkpoint_id), None)
        return self.latest or (self.history[0] if self.history else None)

    async def alist(self, config, limit=200):
        self.alist_limits.append(limit)
        for item in self.history[:limit]:
            yield item


class FakeEventStore:
    def __init__(self, rows):
        self.rows = rows

    async def list_messages(self, thread_id, *, limit=50, before_seq=None, after_seq=None):
        return self.rows[-limit:]


class FakeRunManager:
    def __init__(self, records):
        self.records = records

    async def list_by_thread(self, thread_id, *, user_id=None, limit=100):
        return self.records[:limit]

    async def get(self, run_id, *, user_id=None):
        return next((record for record in self.records if record.run_id == run_id), None)


def _request(checkpointer, event_store, *, run_manager=None, user_id="user-1"):
    from app.gateway.auth_disabled import AUTH_SOURCE_SESSION

    return SimpleNamespace(
        app=SimpleNamespace(
            state=SimpleNamespace(
                checkpointer=checkpointer,
                run_event_store=event_store,
                run_manager=run_manager or FakeRunManager([]),
            )
        ),
        state=SimpleNamespace(user=SimpleNamespace(id=user_id), auth_source=AUTH_SOURCE_SESSION),
    )


def test_prepare_regenerate_payload_returns_clean_input_and_base_checkpoint():
    from app.gateway.routers.thread_runs import _prepare_regenerate_payload

    human = HumanMessage(
        id="human-1",
        content="<uploaded_files>injected</uploaded_files>\n\n/data-analysis analyze data.csv",
        additional_kwargs={
            ORIGINAL_USER_CONTENT_KEY: "/data-analysis analyze data.csv",
            "files": [{"filename": "data.csv", "path": "/mnt/user-data/uploads/data.csv"}],
        },
    )
    ai = AIMessage(id="ai-1", content="answer v1")
    base = _checkpoint("ckpt-base", [])
    after_human = _checkpoint("ckpt-human", [human])
    latest = _checkpoint("ckpt-ai", [human, ai])
    checkpointer = FakeCheckpointer([latest, after_human, base])
    event_store = FakeEventStore(
        [
            {
                "run_id": "run-old",
                "event_type": "llm.ai.response",
                "category": "message",
                "content": {"id": "ai-1", "type": "ai", "content": "answer v1"},
                "metadata": {"caller": "lead_agent"},
            }
        ]
    )

    response = asyncio.run(_prepare_regenerate_payload("thread-1", "ai-1", _request(checkpointer, event_store)))

    assert response.checkpoint == {
        "checkpoint_ns": "",
        "checkpoint_id": "ckpt-base",
        "checkpoint_map": None,
    }
    assert response.target_run_id == "run-old"
    assert response.metadata == {
        "regenerate_from_message_id": "ai-1",
        "regenerate_from_run_id": "run-old",
        "regenerate_checkpoint_id": "ckpt-base",
    }
    regenerated_human = response.input["messages"][0]
    assert regenerated_human["id"] == "human-1"
    assert regenerated_human["content"] == [{"type": "text", "text": "/data-analysis analyze data.csv"}]
    assert regenerated_human["additional_kwargs"] == {"files": [{"filename": "data.csv", "path": "/mnt/user-data/uploads/data.csv"}]}


def test_prepare_regenerate_payload_rejects_non_latest_assistant():
    from app.gateway.routers.thread_runs import _prepare_regenerate_payload

    human = HumanMessage(id="human-1", content="question")
    old_ai = AIMessage(id="ai-old", content="old")
    latest_ai = AIMessage(id="ai-latest", content="latest")
    base = _checkpoint("ckpt-base", [])
    after_human = _checkpoint("ckpt-human", [human])
    latest = _checkpoint("ckpt-latest", [human, old_ai, latest_ai])
    checkpointer = FakeCheckpointer([latest, after_human, base])
    event_store = FakeEventStore(
        [
            {
                "run_id": "run-old",
                "event_type": "ai_message",
                "category": "message",
                "content": {"id": "ai-old", "type": "ai", "content": "old"},
                "metadata": {"caller": "lead_agent"},
            }
        ]
    )

    with pytest.raises(HTTPException) as exc:
        asyncio.run(_prepare_regenerate_payload("thread-1", "ai-old", _request(checkpointer, event_store)))

    assert exc.value.status_code == 409
    assert exc.value.detail == "Only the latest assistant message can be regenerated"


def test_prepare_regenerate_payload_falls_back_to_matching_run_when_events_are_missing():
    from app.gateway.routers.thread_runs import _prepare_regenerate_payload

    human = HumanMessage(id="human-1", content="question")
    ai = AIMessage(id="ai-1", content="answer")
    base = _checkpoint("ckpt-base", [])
    after_human = _checkpoint("ckpt-human", [human])
    latest = _checkpoint("ckpt-ai", [human, ai])
    checkpointer = FakeCheckpointer([latest, after_human, base])
    run_manager = FakeRunManager(
        [
            SimpleNamespace(run_id="run-latest", status=RunStatus.success, last_ai_message="answer"),
            SimpleNamespace(run_id="run-older", status=RunStatus.error, last_ai_message="answer"),
        ]
    )

    response = asyncio.run(
        _prepare_regenerate_payload(
            "thread-1",
            "ai-1",
            _request(checkpointer, FakeEventStore([]), run_manager=run_manager),
        )
    )

    assert response.target_run_id == "run-latest"
    assert response.metadata["regenerate_from_run_id"] == "run-latest"


def test_prepare_regenerate_payload_rejects_unverified_run_fallback_when_events_are_missing():
    from app.gateway.routers.thread_runs import _prepare_regenerate_payload

    human = HumanMessage(id="human-1", content="question")
    ai = AIMessage(id="ai-1", content="answer")
    base = _checkpoint("ckpt-base", [])
    after_human = _checkpoint("ckpt-human", [human])
    latest = _checkpoint("ckpt-ai", [human, ai])
    checkpointer = FakeCheckpointer([latest, after_human, base])
    run_manager = FakeRunManager(
        [
            SimpleNamespace(run_id="run-latest", status=RunStatus.success, last_ai_message="different"),
        ]
    )

    with pytest.raises(HTTPException) as exc:
        asyncio.run(
            _prepare_regenerate_payload(
                "thread-1",
                "ai-1",
                _request(checkpointer, FakeEventStore([]), run_manager=run_manager),
            )
        )

    assert exc.value.status_code == 409
    assert exc.value.detail == "Could not find source run for assistant message"


def test_prepare_regenerate_payload_requires_addressable_checkpoint_before_human():
    from app.gateway.routers.thread_runs import _prepare_regenerate_payload

    human = HumanMessage(id="human-1", content="question")
    ai = AIMessage(id="ai-1", content="answer")
    latest = _checkpoint("ckpt-ai", [human, ai])
    checkpointer = FakeCheckpointer([latest])
    event_store = FakeEventStore(
        [
            {
                "run_id": "run-old",
                "event_type": "llm.ai.response",
                "category": "message",
                "content": {"id": "ai-1", "type": "ai", "content": "answer"},
                "metadata": {"caller": "lead_agent"},
            }
        ]
    )

    with pytest.raises(HTTPException) as exc:
        asyncio.run(_prepare_regenerate_payload("thread-1", "ai-1", _request(checkpointer, event_store)))

    assert exc.value.status_code == 409
    assert exc.value.detail == "Could not find an addressable checkpoint before the target user message"
    assert checkpointer.alist_limits == [200]


def test_prepare_regenerate_payload_reports_recent_checkpoint_scan_limit():
    from app.gateway.routers.thread_runs import _prepare_regenerate_payload

    human = HumanMessage(id="human-1", content="question")
    ai = AIMessage(id="ai-1", content="answer")
    latest = _checkpoint("ckpt-latest", [human, ai])
    history_without_human = [_checkpoint(f"ckpt-{index}", []) for index in range(201)]
    checkpointer = FakeCheckpointer(history_without_human, latest=latest)
    event_store = FakeEventStore(
        [
            {
                "run_id": "run-old",
                "event_type": "llm.ai.response",
                "category": "message",
                "content": {"id": "ai-1", "type": "ai", "content": "answer"},
                "metadata": {"caller": "lead_agent"},
            }
        ]
    )

    with pytest.raises(HTTPException) as exc:
        asyncio.run(_prepare_regenerate_payload("thread-1", "ai-1", _request(checkpointer, event_store)))

    assert exc.value.status_code == 409
    assert exc.value.detail == "Could not locate target user message in recent checkpoint history (limit=200)"
    assert checkpointer.alist_limits == [200]


def _edit_request(messages, *, status=RunStatus.success, run_thread_id="thread-1", ai_id="ai-1"):
    """A thread whose latest turn was produced by ``run-old``."""
    history = [_checkpoint("ckpt-ai", messages), _checkpoint("ckpt-human", messages[:1]), _checkpoint("ckpt-base", [])]
    rows = [{"run_id": "run-old", "event_type": "llm.ai.response", "content": {"id": ai_id, "type": "ai"}}]
    record = SimpleNamespace(run_id="run-old", thread_id=run_thread_id, status=status)
    return _request(FakeCheckpointer(history), FakeEventStore(rows), run_manager=FakeRunManager([record]))


def _prepare_edit(request, *, human_id="human-1", text="new question"):
    from app.gateway.routers.thread_runs import _prepare_edit_regenerate_payload

    return asyncio.run(_prepare_edit_regenerate_payload("thread-1", human_id, text, request))


def test_prepare_edit_replaces_text_and_keeps_attachments():
    files = [{"filename": "data.csv", "path": "/mnt/user-data/uploads/data.csv"}]
    human = HumanMessage(
        id="human-1",
        content="<uploaded_files>injected</uploaded_files>\n\nold question",
        additional_kwargs={ORIGINAL_USER_CONTENT_KEY: "old question", "files": files, "run_id": "run-old", "timestamp": "2026-01-01T00:00:00+00:00"},
    )

    response = _prepare_edit(_edit_request([human, AIMessage(id="ai-1", content="answer")]), text="  new question  ")

    edited = response.input["messages"][0]
    assert edited["content"] == [{"type": "text", "text": "new question"}]
    assert edited["additional_kwargs"] == {"files": files}
    assert edited["id"] == response.replacement_human_message_id != "human-1"
    assert response.checkpoint["checkpoint_id"] == "ckpt-base"
    assert response.source_message_ids == ["human-1", "ai-1"]
    assert response.target_run_id == "run-old"
    assert response.metadata == {
        "replay_kind": "edit",
        "regenerate_from_message_id": "ai-1",
        "regenerate_from_run_id": "run-old",
        "regenerate_checkpoint_id": "ckpt-base",
        "edit_from_message_id": "human-1",
        "edit_message_id": response.replacement_human_message_id,
    }


@pytest.mark.parametrize(
    ("messages", "kwargs", "detail"),
    [
        ([HumanMessage(id="human-1", content="q"), AIMessage(id="ai-1", content="a")], {"text": "   "}, "Edited message cannot be empty"),
        ([HumanMessage(id="human-1", content="q"), AIMessage(id="ai-1", content="a")], {"text": " q "}, "Edited message is unchanged"),
        (
            [HumanMessage(id="human-1", content="q"), AIMessage(id="ai-1", content="a"), HumanMessage(id="human-2", content="q2"), AIMessage(id="ai-2", content="a2")],
            {},
            "Only the latest completed user turn can be edited",
        ),
        ([HumanMessage(id="human-1", content="q")], {}, "Only completed assistant text turns can be edited"),
        (
            [HumanMessage(id="human-1", content="q"), AIMessage(id="ai-1", content="calling", tool_calls=[{"name": "bash", "args": {}, "id": "call-1"}])],
            {},
            "Only completed assistant text turns can be edited",
        ),
    ],
)
def test_prepare_edit_rejects_uneditable_turns(messages, kwargs, detail):
    with pytest.raises(HTTPException) as exc:
        _prepare_edit(_edit_request(messages), **kwargs)

    assert exc.value.status_code == 409
    assert exc.value.detail == detail


@pytest.mark.parametrize(
    ("request_kwargs", "detail"),
    [
        ({"status": RunStatus.error}, "Only successful assistant runs can be edited and rerun"),
        ({"run_thread_id": "thread-2"}, "Could not find source run for assistant message"),
    ],
)
def test_prepare_edit_requires_successful_run_in_same_thread(request_kwargs, detail):
    messages = [HumanMessage(id="human-1", content="q"), AIMessage(id="ai-1", content="a")]

    with pytest.raises(HTTPException) as exc:
        _prepare_edit(_edit_request(messages, **request_kwargs))

    assert exc.value.status_code == 409
    assert exc.value.detail == detail


@pytest.mark.parametrize("earlier_turns", [0, 1])
@pytest.mark.parametrize(("action", "prompt"), [("edit", "new question"), ("regenerate", "old question")])
def test_replay_holds_the_prompt_once_and_keeps_the_reminder(action, prompt, earlier_turns):
    """Fork a real graph whose first turn is re-keyed by the context reminder."""
    from langgraph.checkpoint.base import empty_checkpoint
    from langgraph.checkpoint.memory import InMemorySaver
    from langgraph.graph import START, MessagesState, StateGraph

    from app.gateway.routers.thread_runs import _prepare_edit_regenerate_payload, _prepare_regenerate_payload
    from vassilflow.agents.middlewares.dynamic_context_middleware import DynamicContextMiddleware, _is_user_injection_target, is_dynamic_context_reminder

    def inject(state):
        messages = state["messages"]
        target = next((message for message in messages if _is_user_injection_target(message)), None)
        if target is None or any(is_dynamic_context_reminder(message) for message in messages):
            return {}
        return {"messages": DynamicContextMiddleware._make_reminder_and_user_messages(target, "reminder", reminder_date="2026-01-01, Thursday")}

    async def scenario():
        saver = InMemorySaver()
        config = {"configurable": {"thread_id": "thread-1", "checkpoint_ns": ""}}
        # POST /api/threads seeds an empty checkpoint before the first run.
        await saver.aput(config, empty_checkpoint(), {"source": "input", "step": -1}, {})
        builder = StateGraph(MessagesState)
        builder.add_node("inject", inject)
        builder.add_node("model", lambda state: {"messages": [AIMessage(id=f"ai-{len(state['messages'])}", content="answer")]})
        builder.add_edge(START, "inject")
        builder.add_edge("inject", "model")
        graph = builder.compile(checkpointer=saver)
        for index in range(earlier_turns):
            await graph.ainvoke({"messages": [HumanMessage(id=f"earlier-{index}", content="earlier")]}, config)
        result = await graph.ainvoke({"messages": [HumanMessage(id="human-1", content="old question")]}, config)
        human, answer = result["messages"][-2:]

        rows = [{"run_id": "run-old", "event_type": "llm.ai.response", "content": {"id": answer.id, "type": "ai"}}]
        record = SimpleNamespace(run_id="run-old", thread_id="thread-1", status=RunStatus.success)
        request = _request(saver, FakeEventStore(rows), run_manager=FakeRunManager([record]))
        if action == "edit":
            prepared = await _prepare_edit_regenerate_payload("thread-1", human.id, "new question", request)
        else:
            prepared = await _prepare_regenerate_payload("thread-1", answer.id, request)
        fork = {"configurable": {"thread_id": "thread-1", **{k: v for k, v in prepared.checkpoint.items() if v is not None}}}
        return (await graph.ainvoke(prepared.input, fork))["messages"]

    messages = asyncio.run(scenario())

    assert [message_to_text(message) for message in messages if message.type == "human"] == ["earlier"] * earlier_turns + [prompt]
    assert sum(is_dynamic_context_reminder(message) for message in messages) == 1
    assert [message.type for message in messages][-1] == "ai"
