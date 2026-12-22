from __future__ import annotations

import itertools
from types import SimpleNamespace

import pytest
from langchain.agents import create_agent
from langchain.agents.middleware.types import AgentMiddleware, ModelRequest, ModelResponse
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.tools import tool
from pydantic import ValidationError

from vassilflow.agents.middlewares.progress_guard_middleware import (
    PROGRESS_GUARD_KEY,
    PROGRESS_GUARD_MESSAGE_NAME,
    STEP_BUDGET_CAPPED_STOP_REASON,
    ProgressGuardMiddleware,
    find_repeated_tail,
)
from vassilflow.config.progress_guard_config import ArgumentRepetitionConfig, ProgressGuardConfig, ResearchStallConfig, StepBudgetConfig


def _runtime(run_id: str = "run-1", thread_id: str = "thread-1") -> SimpleNamespace:
    return SimpleNamespace(context={"thread_id": thread_id, "run_id": run_id})


def _tool_request(name: str, args: dict, *, call_id: str = "call-1", runtime=None) -> SimpleNamespace:
    return SimpleNamespace(tool_call={"name": name, "args": args, "id": call_id}, runtime=runtime or _runtime())


def _model_request(runtime=None, messages=None) -> ModelRequest:
    return ModelRequest(model=None, messages=messages or [HumanMessage(content="task")], system_message=None, tool_choice=None, tools=[], response_format=None, state={"messages": []}, runtime=runtime or _runtime())


def _capture_handler(reply: AIMessage | None = None):
    seen: list[ModelRequest] = []

    def handler(request: ModelRequest) -> ModelResponse:
        seen.append(request)
        return ModelResponse(result=[reply or AIMessage(content="ok")])

    return seen, handler


def _notices(request: ModelRequest) -> list[str]:
    return [message.content for message in request.messages if isinstance(message, HumanMessage) and message.name == PROGRESS_GUARD_MESSAGE_NAME]


# ---------------------------------------------------------------- repetition


def test_repeated_tail_detects_a_runaway_loop_cut_mid_unit() -> None:
    config = ArgumentRepetitionConfig()
    body = "def handler(request):\n    return build_response(request)\n\n"
    loop = "    result = compute_value(item, cache)\n" * 120
    text = body + loop + "    result = comp"

    tail = find_repeated_tail(text, config)

    assert tail is not None
    assert tail.period == len("    result = compute_value(item, cache)\n")
    assert tail.repeats >= 119
    assert tail.coverage > 0.9


@pytest.mark.parametrize(
    "text",
    [
        "short " * 20,
        "".join(f"line {index}: value {index * 7 % 13}\n" for index in range(400)),
        "# Title\n\n" + "=" * 3000 + "\n",
        "| a | b |\n" + "|---|---|\n" * 5 + "body text that does not repeat at the end " * 1 + "x" * 0,
    ],
)
def test_repeated_tail_ignores_normal_and_separator_text(text: str) -> None:
    assert find_repeated_tail(text, ArgumentRepetitionConfig()) is None


def test_wrap_tool_call_rejects_degenerate_arguments_without_running_the_tool() -> None:
    middleware = ProgressGuardMiddleware(ProgressGuardConfig())
    content = "intro\n" + "SELECT id, name FROM customers;\n" * 200
    request = _tool_request("write_file", {"path": "/mnt/user-data/workspace/a.sql", "content": content}, call_id="w1")
    calls = []

    result = middleware.wrap_tool_call(request, lambda req: calls.append(req) or ToolMessage(content="written", tool_call_id="w1"))

    assert calls == []
    assert isinstance(result, ToolMessage)
    assert result.status == "error"
    assert result.tool_call_id == "w1"
    assert result.additional_kwargs[PROGRESS_GUARD_KEY]["reason"] == "degenerate_argument_repetition"
    assert result.additional_kwargs[PROGRESS_GUARD_KEY]["argument"] == "content"
    assert "not executed" in result.content


def test_argument_check_can_be_disabled() -> None:
    middleware = ProgressGuardMiddleware(ProgressGuardConfig(argument_repetition=ArgumentRepetitionConfig(enabled=False)))
    content = "SELECT id, name FROM customers;\n" * 200
    request = _tool_request("write_file", {"content": content}, call_id="w1")

    result = middleware.wrap_tool_call(request, lambda req: ToolMessage(content="written", tool_call_id="w1"))

    assert result.content == "written"


# ------------------------------------------------------------ research stall


def _read(middleware: ProgressGuardMiddleware, path: str, content: str, *, runtime=None) -> None:
    request = _tool_request("read_file", {"path": path, "description": "look"}, runtime=runtime)
    middleware.wrap_tool_call(request, lambda req: ToolMessage(content=content, tool_call_id="call-1"))


def test_research_streak_injects_one_notice_per_level() -> None:
    middleware = ProgressGuardMiddleware(ProgressGuardConfig(step_budget=StepBudgetConfig(enabled=False)))
    for index in range(8):
        _read(middleware, f"/w/file{index}.py", f"content {index}")

    seen, handler = _capture_handler()
    middleware.wrap_model_call(_model_request(), handler)
    middleware.wrap_model_call(_model_request(), handler)

    assert len(_notices(seen[0])) == 1
    assert "last 8 tool calls only read or searched" in _notices(seen[0])[0]
    # The notice is consumed once and never written to state.
    assert _notices(seen[1]) == []

    for index in range(8, 16):
        _read(middleware, f"/w/file{index}.py", f"content {index}")
    middleware.wrap_model_call(_model_request(), handler)
    assert "Stop exploring" in _notices(seen[2])[0]


def test_unchanged_rereads_trigger_the_notice_early_and_are_listed() -> None:
    middleware = ProgressGuardMiddleware(ProgressGuardConfig(step_budget=StepBudgetConfig(enabled=False)))
    _read(middleware, "/w/api.py", "routes v1")
    for _ in range(3):
        _read(middleware, "/w/api.py", "routes v1")

    seen, handler = _capture_handler()
    middleware.wrap_model_call(_model_request(), handler)

    notice = _notices(seen[0])[0]
    assert "3 of them returned content unchanged" in notice
    assert "read_file /w/api.py" in notice


def test_changed_content_is_not_a_redundant_read() -> None:
    middleware = ProgressGuardMiddleware(ProgressGuardConfig(step_budget=StepBudgetConfig(enabled=False)))
    for version in range(4):
        _read(middleware, "/w/api.py", f"routes v{version}")

    seen, handler = _capture_handler()
    middleware.wrap_model_call(_model_request(), handler)

    assert _notices(seen[0]) == []


def test_a_producing_action_ends_the_streak() -> None:
    middleware = ProgressGuardMiddleware(ProgressGuardConfig(step_budget=StepBudgetConfig(enabled=False)))
    for index in range(7):
        _read(middleware, f"/w/file{index}.py", f"content {index}")
    middleware.wrap_tool_call(_tool_request("write_file", {"path": "/w/out.py", "content": "x = 1\n"}), lambda req: ToolMessage(content="ok", tool_call_id="call-1"))
    # Planning tools are neutral: they neither count nor reset.
    middleware.wrap_tool_call(_tool_request("write_todos", {"todos": []}), lambda req: ToolMessage(content="ok", tool_call_id="call-1"))
    for index in range(7):
        _read(middleware, f"/w/other{index}.py", f"other {index}")

    seen, handler = _capture_handler()
    middleware.wrap_model_call(_model_request(), handler)

    assert _notices(seen[0]) == []


def test_observe_mode_records_without_telling_the_model() -> None:
    middleware = ProgressGuardMiddleware(ProgressGuardConfig(step_budget=StepBudgetConfig(enabled=False), research_stall=ResearchStallConfig(mode="observe")))
    recorded: list[tuple] = []
    journal = SimpleNamespace(record_middleware=lambda tag, **kwargs: recorded.append((tag, kwargs)))
    runtime = SimpleNamespace(context={"thread_id": "t", "run_id": "r", "__run_journal": journal})
    for index in range(8):
        _read(middleware, f"/w/file{index}.py", f"content {index}", runtime=runtime)

    seen, handler = _capture_handler()
    middleware.wrap_model_call(_model_request(runtime=runtime), handler)

    assert _notices(seen[0]) == []
    assert recorded[0][0] == "progress_guard"
    assert recorded[0][1]["action"] == "research_stall"
    assert recorded[0][1]["changes"]["streak"] == 8


def test_streaks_are_scoped_per_run() -> None:
    middleware = ProgressGuardMiddleware(ProgressGuardConfig(step_budget=StepBudgetConfig(enabled=False)))
    for index in range(8):
        _read(middleware, f"/w/file{index}.py", f"content {index}", runtime=_runtime("run-a"))

    seen, handler = _capture_handler()
    middleware.wrap_model_call(_model_request(runtime=_runtime("run-b")), handler)

    assert _notices(seen[0]) == []


def test_notice_survives_a_failed_model_call() -> None:
    middleware = ProgressGuardMiddleware(ProgressGuardConfig(step_budget=StepBudgetConfig(enabled=False)))
    for index in range(8):
        _read(middleware, f"/w/file{index}.py", f"content {index}")

    def failing(request):
        raise RuntimeError("provider down")

    with pytest.raises(RuntimeError):
        middleware.wrap_model_call(_model_request(), failing)
    seen, handler = _capture_handler()
    middleware.wrap_model_call(_model_request(), handler)

    assert len(_notices(seen[0])) == 1


# --------------------------------------------------------------- step budget


def _with_steps(monkeypatch: pytest.MonkeyPatch, middleware: ProgressGuardMiddleware, limit: int, steps):
    iterator = iter(steps)
    current = {}

    def config():
        return {"recursion_limit": limit, "metadata": {"langgraph_step": current["step"], "vassilflow_graph_invocation_id": "inv-1"}}

    monkeypatch.setattr(middleware, "_runnable_config", config)

    def advance():
        current["step"] = next(iterator)

    return advance


def test_step_budget_warns_then_turns_the_last_call_into_a_report(monkeypatch: pytest.MonkeyPatch) -> None:
    middleware = ProgressGuardMiddleware(ProgressGuardConfig(research_stall=ResearchStallConfig(enabled=False)))
    # 10 steps per model call against a limit of 100.
    advance = _with_steps(monkeypatch, middleware, 100, [3, 13, 23, 33, 43, 53, 63, 73, 83, 93])
    runtime = _runtime()
    tool_reply = AIMessage(content="", tool_calls=[{"name": "read_file", "args": {"path": "/w/a"}, "id": "c1"}])
    seen, handler = _capture_handler(tool_reply)

    results = []
    for _ in range(10):
        advance()
        results.append(middleware.wrap_model_call(_model_request(runtime=runtime), handler))
        if STEP_BUDGET_CAPPED_STOP_REASON == runtime.context.get("stop_reason"):
            break

    notices = [_notices(request) for request in seen]
    assert notices[0] == []
    wrap_up_index = next(index for index, found in enumerate(notices) if found and "model call(s) remain" in found[0])
    final_index = next(index for index, found in enumerate(notices) if found and "last model call" in found[0])
    assert wrap_up_index < final_index
    final = results[final_index].result[0]
    assert final.tool_calls == []
    assert "step budget" in final.content
    assert runtime.context["stop_reason"] == STEP_BUDGET_CAPPED_STOP_REASON
    # The final call happens while steps remain for the after-model hooks.
    assert 3 + 10 * final_index < 100


def test_step_budget_counts_a_retried_call_once(monkeypatch: pytest.MonkeyPatch) -> None:
    middleware = ProgressGuardMiddleware(ProgressGuardConfig())
    advance = _with_steps(monkeypatch, middleware, 1000, [5, 5, 5])
    seen, handler = _capture_handler()
    for _ in range(3):
        advance()
        middleware.wrap_model_call(_model_request(), handler)

    calls = next(iter(middleware._model_calls.values()))
    assert calls.steps == [5]


def test_step_budget_keeps_an_existing_stop_reason(monkeypatch: pytest.MonkeyPatch) -> None:
    middleware = ProgressGuardMiddleware(ProgressGuardConfig())
    advance = _with_steps(monkeypatch, middleware, 100, [3, 13, 23, 33, 43, 53, 63, 73, 83, 93])
    runtime = SimpleNamespace(context={"thread_id": "t", "run_id": "r", "stop_reason": "loop_capped"})
    seen, handler = _capture_handler()
    for _ in range(10):
        advance()
        middleware.wrap_model_call(_model_request(runtime=runtime), handler)

    assert any("last model call" in found[0] for found in map(_notices, seen) if found)
    assert runtime.context["stop_reason"] == "loop_capped"


def test_step_budget_waits_for_one_measured_call(monkeypatch: pytest.MonkeyPatch) -> None:
    # Before a second call the step cost is unknown, so even a first call close
    # to the limit runs untouched instead of being cut on a guess.
    middleware = ProgressGuardMiddleware(ProgressGuardConfig())
    advance = _with_steps(monkeypatch, middleware, 1000, [990])
    runtime = _runtime()
    seen, handler = _capture_handler(AIMessage(content="", tool_calls=[{"name": "ls", "args": {}, "id": "c1"}]))
    advance()
    result = middleware.wrap_model_call(_model_request(runtime=runtime), handler)

    assert _notices(seen[0]) == []
    assert result.result[0].tool_calls
    assert "stop_reason" not in runtime.context


def test_step_budget_leaves_a_short_budget_alone(monkeypatch: pytest.MonkeyPatch) -> None:
    # 20 steps per call against a limit of 100 fit five calls, fewer than twice
    # wrap_up_model_calls: such a budget is short by intent and keeps the plain limit.
    middleware = ProgressGuardMiddleware(ProgressGuardConfig())
    advance = _with_steps(monkeypatch, middleware, 100, [14, 34, 54, 74])
    runtime = _runtime()
    seen, handler = _capture_handler(AIMessage(content="", tool_calls=[{"name": "ls", "args": {}, "id": "c1"}]))
    for _ in range(4):
        advance()
        middleware.wrap_model_call(_model_request(runtime=runtime), handler)

    assert all(_notices(request) == [] for request in seen)
    assert "stop_reason" not in runtime.context


def test_step_budget_is_inactive_without_a_recursion_limit() -> None:
    middleware = ProgressGuardMiddleware(ProgressGuardConfig())
    seen, handler = _capture_handler()
    middleware.wrap_model_call(_model_request(), handler)
    assert _notices(seen[0]) == []


def test_config_rejects_inverted_thresholds() -> None:
    with pytest.raises(ValidationError):
        StepBudgetConfig(wrap_up_model_calls=1, final_model_calls=2)
    with pytest.raises(ValidationError):
        ResearchStallConfig(nudge_after=10, escalate_after=5)
    with pytest.raises(ValidationError):
        ArgumentRepetitionConfig(min_repeats=True)


# ------------------------------------------------------------ real graph run


class _AlwaysReadsModel(BaseChatModel):
    """A model that never stops exploring, as in the recursion-capped run."""

    seen_final_notice: bool = False

    @property
    def _llm_type(self) -> str:
        return "always-reads"

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        if any(isinstance(message, HumanMessage) and message.name == PROGRESS_GUARD_MESSAGE_NAME and "last model call" in str(message.content) for message in messages):
            self.seen_final_notice = True
        call_id = f"call-{next(_CALL_IDS)}"
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content="", tool_calls=[{"name": "lookup", "args": {"query": call_id}, "id": call_id}]))])


_CALL_IDS = itertools.count()


@tool
def lookup(query: str) -> str:
    """Look something up."""
    return f"result for {query}"


def test_a_real_graph_ends_with_a_report_instead_of_a_recursion_error() -> None:
    model = _AlwaysReadsModel()
    middleware = ProgressGuardMiddleware(ProgressGuardConfig())
    graph = create_agent(model=model, tools=[lookup], middleware=[middleware])
    context = {"thread_id": "thread-graph", "run_id": "run-graph"}

    state = graph.invoke({"messages": [HumanMessage(content="explore forever")]}, config={"recursion_limit": 40}, context=context)

    last = state["messages"][-1]
    assert isinstance(last, AIMessage)
    assert last.tool_calls == []
    assert model.seen_final_notice
    assert context["stop_reason"] == STEP_BUDGET_CAPPED_STOP_REASON


def test_the_step_budget_starts_again_with_every_run_of_a_thread() -> None:
    # The step number of a checkpointed thread keeps growing over its runs, but the
    # limit is per run. A long chat used to be cut at the second model call.
    from langgraph.checkpoint.memory import InMemorySaver

    model = _AlwaysReadsModel()
    chain = [type(f"Hooks{index}", (_EveryHookMiddleware,), {})() for index in range(3)]
    graph = create_agent(model=model, tools=[lookup], middleware=[ProgressGuardMiddleware(ProgressGuardConfig()), *chain], checkpointer=InMemorySaver())
    calls = []
    for run in range(4):
        config = {"recursion_limit": 200, "configurable": {"thread_id": "long-chat"}}
        context = {"thread_id": "long-chat", "run_id": f"run-{run}"}
        state = graph.invoke({"messages": [HumanMessage(content="explore forever")]}, config=config, context=context)
        assert context["stop_reason"] == STEP_BUDGET_CAPPED_STOP_REASON
        last_user = max(index for index, message in enumerate(state["messages"]) if isinstance(message, HumanMessage) and message.content == "explore forever")
        calls.append(sum(isinstance(message, AIMessage) for message in state["messages"][last_user:]))

    assert graph.get_state(config).metadata["step"] > 2 * 200
    assert calls[0] > 5
    assert calls == [calls[0]] * 4


class _EveryHookMiddleware(AgentMiddleware):
    """Adds one graph node per hook, like the lead agent's long middleware chain."""

    def before_agent(self, state, runtime):
        return None

    def before_model(self, state, runtime):
        return None

    def after_model(self, state, runtime):
        return None

    def after_agent(self, state, runtime):
        return None


@pytest.mark.parametrize("limit", [200, 300, 400])
def test_a_long_hook_chain_still_ends_with_a_report(limit: int) -> None:
    # The after-agent hooks run once after the final call. With six of them and
    # a small limit the report used to land a few steps before the limit and the
    # run still ended in a recursion error, as in the harness-search sessions.
    model = _AlwaysReadsModel()
    chain = [type(f"Hooks{index}", (_EveryHookMiddleware,), {})() for index in range(6)]
    graph = create_agent(model=model, tools=[lookup], middleware=[ProgressGuardMiddleware(ProgressGuardConfig()), *chain])
    context = {"thread_id": f"thread-chain-{limit}", "run_id": "run-chain"}

    state = graph.invoke({"messages": [HumanMessage(content="explore forever")]}, config={"recursion_limit": limit}, context=context)

    assert state["messages"][-1].tool_calls == []
    assert model.seen_final_notice
    assert context["stop_reason"] == STEP_BUDGET_CAPPED_STOP_REASON
