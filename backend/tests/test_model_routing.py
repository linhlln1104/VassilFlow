"""Model strategies: ranking, admission, the run that uses the choice, and its record."""

from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace

import httpx
import pytest
from test_extension_agent_runs import PolicyProjects, host, runtime  # noqa: F401
from vassilflow_extension_api.agent_runs import AgentRunError

from vassilflow.config.app_config import AppConfig, set_app_config
from vassilflow.config.write_check_config import WriteCheckConfig
from vassilflow.models.data_policy import project_model_policy
from vassilflow.models.routing import ModelRoutingError, available_strategies, choose_model, model_price


def _price(price_in: float, price_out: float, currency: str = "USD") -> dict:
    return {"currency": currency, "input_per_million": price_in, "output_per_million": price_out}


def _model(name: str, **fields) -> dict:
    return {"name": name, "use": "langchain_openai:ChatOpenAI", "model": name, "api_key": "synthetic-test-key", "base_url": f"http://{name}.example.test/v1", **fields}


# Listed so that no strategy gets its answer from the order alone.
MODELS = [
    _model("middle", pricing=_price(1, 4), routing={"quality": 3}, locality="remote"),
    _model("strong", pricing=_price(5, 20), routing={"quality": 5}, supports_vision=True),
    _model("cheap", pricing=_price(0.1, 0.4), routing={"quality": 2}),
    _model("home", routing={"quality": 1}, locality="local"),
    _model("textonly", pricing=_price(0, 0), routing={"quality": 5, "tool_calling": False}),
]


def _config(models=MODELS, *, authorization: dict | None = None, data_policy: str = "any", **routing) -> AppConfig:
    return AppConfig.model_validate(
        {
            "sandbox": {"use": "vassilflow.sandbox.local:LocalSandboxProvider"},
            "models": models,
            "model_policy": {"data_policy": data_policy, "routing": {"enabled": True, **routing}},
            **({"authorization": authorization} if authorization else {}),
        }
    )


def _choose(config: AppConfig, strategy: str, **kwargs):
    return choose_model(config, strategy, authorized=lambda names: names, **kwargs)


@pytest.mark.parametrize(
    "strategy,signals,model,applied,reason",
    [
        ("economy", {}, "home", "economy", "economy"),
        ("performance", {}, "strong", "performance", "performance"),
        # The cheapest of the models rated 3 or better, not the cheapest of all.
        ("balanced", {}, "middle", "balanced", "balanced"),
        ("local_only", {}, "home", "local_only", "local_only"),
        ("custom", {}, "cheap", "custom", "custom"),
        # Only one model sees images, so it wins under every strategy that allows it.
        ("economy", {"needs_vision": True}, "strong", "economy", "economy"),
        ("auto", {"thinking_enabled": False}, "home", "economy", "auto_direct"),
        ("auto", {}, "middle", "balanced", "auto_thinking"),
        ("auto", {"is_plan_mode": True}, "strong", "performance", "auto_plan"),
        ("auto", {"previous_verdict": "failed"}, "strong", "performance", "auto_after_failure"),
        # A run that ran out of budget says nothing about the model.
        ("auto", {"previous_verdict": "partial"}, "middle", "balanced", "auto_thinking"),
        ("auto", {"is_plan_mode": True, "previous_verdict": "failed"}, "strong", "performance", "auto_plan"),
    ],
)
def test_each_strategy_ranks_by_what_the_operator_declared(strategy, signals, model, applied, reason):
    choice = _choose(_config(custom_order=["missing", "cheap", "strong"]), strategy, signals=signals)
    assert (choice.model, choice.applied, choice.reason, choice.notes) == (model, applied, reason, ())
    rows = {row["model"]: row for row in choice.considered}
    assert choice.considered[0]["model"] == model and set(rows) == {m["name"] for m in MODELS}
    # A free model that cannot call tools never runs an agent, and the record says why.
    assert rows["textonly"]["excluded"] == ("not_local" if strategy == "local_only" else "no_tool_calling")
    assert rows["home"]["local"] is True and rows["home"]["price"] == 0
    json.dumps(choice.payload())


def test_missing_facts_are_reported_instead_of_guessed():
    bare = [_model("first"), _model("second")]
    for strategy, note in (("economy", "no_prices"), ("performance", "no_quality"), ("balanced", "below_balanced_quality")):
        choice = _choose(_config(bare), strategy)
        assert choice.model == "first" and note in choice.notes
    # Prices in two currencies do not compare, so the rating and the order decide.
    mixed = [_model("euro", pricing=_price(1, 1, "EUR")), _model("dollar", pricing=_price(9, 9))]
    choice = _choose(_config(mixed), "economy")
    assert (choice.model, choice.notes) == ("euro", ("prices_not_comparable",))
    assert _choose(_config(bare), "auto", signals={"needs_vision": True}).notes[0] == "no_vision_model"
    # An unknown price is not a free one; a malformed price is unknown.
    config = _config([_model("remote"), _model("broken", pricing={"input_per_million": "x"}), _model("paid", pricing=_price(3, 7)), _model("home", locality="local")])
    assert [model_price(m) for m in config.models] == [None, None, ("USD", 4.0), ("", 0.0)]
    assert _choose(config, "economy", preferred="paid").reason == "preferred"


def test_policy_and_permissions_come_before_any_ranking():
    config = _config()
    assert _choose(config, "performance", preferred="cheap").model == "cheap"
    with project_model_policy("secret"):
        choice = _choose(config, "performance", preferred="strong")
        assert (choice.model, choice.notes) == ("home", ("preferred_unavailable",))
    assert _choose(_config(data_policy="local_only"), "economy").model == "home"
    # A model the caller may not use is not even named.
    choice = choose_model(config, "performance", authorized=lambda names: [n for n in names if n not in {"strong", "home"}], preferred="strong")
    assert choice.model == "middle" and "strong" not in json.dumps(choice.payload()["considered"])
    with pytest.raises(ModelRoutingError, match="local infrastructure"):
        choose_model(config, "local_only", authorized=lambda names: ["strong"])
    with pytest.raises(ModelRoutingError):
        choose_model(config, "economy", authorized=lambda names: [])
    with pytest.raises(ModelRoutingError, match="custom_order"):
        _choose(_config(custom_order=["textonly"]), "custom")


def test_the_picker_only_offers_strategies_that_can_work():
    assert available_strategies(_config()) == ["auto", "economy", "balanced", "performance", "local_only"]
    assert available_strategies(_config(MODELS[:1], custom_order=["middle"])) == ["auto", "economy", "balanced", "performance", "custom"]
    assert available_strategies(_config(enabled=False)) == []
    assert available_strategies(SimpleNamespace(models=[])) == []


@pytest.fixture
def routed(runtime, monkeypatch):  # noqa: F811
    """Real admission, worker and model factory; providers are answered at the transport."""
    from langchain_core.runnables import RunnableConfig
    from langgraph.graph import MessagesState, StateGraph

    from vassilflow.agents.lead_agent.agent import LeadAgentAssembly, _get_runtime_config, _route_model
    from vassilflow.models.factory import create_chat_model

    runs, state, request, _, _ = runtime
    bodies: list[tuple[str, dict]] = []

    def respond(call: httpx.Request) -> httpx.Response:
        bodies.append((call.url.host.split(".")[0], json.loads(call.content)))
        message = {"role": "assistant", "content": "ok"}
        return httpx.Response(200, json={"id": "c", "object": "chat.completion", "created": 1, "model": "m", "choices": [{"index": 0, "message": message, "finish_reason": "stop"}]})

    client = httpx.AsyncClient(transport=httpx.MockTransport(respond))
    agent = SimpleNamespace(model=None)

    def factory(*, config: RunnableConfig, app_config: AppConfig):
        cfg = _get_runtime_config(config)
        choice = _route_model(cfg, requested=cfg.get("model_name"), agent_model=agent.model, app_config=app_config)
        name = choice.model if choice else cfg.get("model_name") or agent.model or app_config.models[0].name
        model = create_chat_model(name, app_config=app_config, attach_tracing=False, http_async_client=client, max_retries=0)

        async def answer(graph_state: MessagesState):
            if child := getattr(state, "child_model", None):
                create_chat_model(child, app_config=app_config, attach_tracing=False)
            return {"messages": [await model.ainvoke(graph_state["messages"])]}

        graph = StateGraph(MessagesState).add_node("answer", answer).set_entry_point("answer").set_finish_point("answer").compile()
        return LeadAgentAssembly(graph=graph, descriptor=None, effective_model=name, model_choice=choice)

    monkeypatch.setattr("app.gateway.services.resolve_agent_factory", lambda _: factory)

    async def run(thread_id: str, content="hello", status="success", **context):
        from app.gateway.routers.thread_runs import get_thread_model_choice

        if await state.thread_store.get(thread_id, user_id=None) is None:
            await runs.create_thread(thread_id=thread_id)
        bodies.clear()
        started = await runs.start(thread_id=thread_id, input={"messages": [{"role": "user", "content": content}]}, context=context or None)
        assert (await runs.wait(thread_id=thread_id, run_id=started.run_id, timeout=10)).status == status
        # The status is known before the worker lets go of the thread.
        if (record := await state.run_manager.get(started.run_id)) and record.task:
            await asyncio.wait({record.task}, timeout=10)
        shown = await get_thread_model_choice.__wrapped__(thread_id, request)
        assert shown.run_id == started.run_id
        return shown.model, shown.choice, [name for name, _ in bodies]

    return SimpleNamespace(run=run, runs=runs, state=state, bodies=bodies, agent=agent)


@pytest.mark.asyncio
async def test_a_run_uses_the_chosen_model_and_records_why(routed):
    # The verdict below is written by hand, so the worker must not write its own.
    set_app_config(_config().model_copy(update={"write_check": WriteCheckConfig(verdict_enabled=False)}))
    # Without a strategy nothing changes: the named model, or the first one, and no record.
    assert await routed.run("t", model_name="cheap") == ("cheap", None, ["cheap"])
    assert await routed.run("t") == ("middle", None, ["middle"])
    model, choice, called = await routed.run("t", model_strategy="performance")
    assert (model, called) == ("strong", ["strong"])
    assert (choice["strategy"], choice["reason"], choice["model"], choice["schema_version"]) == ("performance", "performance", "strong", 1)
    # What the operator declares about a model stays out of the provider request.
    assert not {"routing", "pricing", "locality"} & set(routed.bodies[0][1])
    # Auto follows the mode, and steps up after a run whose checks failed.
    assert (await routed.run("t", model_strategy="auto", thinking_enabled=False))[0] == "home"
    last = (await routed.state.run_store.list_by_thread("t", user_id=None, limit=1))[0]["run_id"]
    await routed.state.run_event_store.put(thread_id="t", run_id=last, event_type="run.verification", category="outputs", content={"verdict": "failed"})
    model, choice, _ = await routed.run("t", model_strategy="auto", thinking_enabled=False)
    assert (model, choice["reason"]) == ("middle", "auto_after_failure")
    # An image needs a model that sees it.
    image = [{"type": "text", "text": "what is this?"}, {"type": "image_url", "image_url": {"url": "data:image/png;base64,AAAA"}}]
    assert (await routed.run("t", image, model_strategy="economy"))[0] == "strong"
    # A preferred model wins while it is allowed.
    model, choice, _ = await routed.run("t", model_strategy="economy", model_name="strong")
    assert (model, choice["reason"]) == ("strong", "preferred")


@pytest.mark.asyncio
async def test_no_strategy_can_leave_the_data_policy(routed):
    set_app_config(_config())
    routed.state.project_repo = PolicyProjects(secret="local_only")
    await routed.runs.create_thread(thread_id="secret", policy_projects=["secret"])
    for strategy in ("auto", "economy", "balanced", "performance", "local_only"):
        # Naming a cloud model as the preference must not send anything there either.
        model, choice, called = await routed.run("secret", model_strategy=strategy, model_name="strong", is_plan_mode=True)
        assert (model, called, choice["notes"][-1]) == ("home", ["home"], "preferred_unavailable")
    # "Local only" binds the whole run in an ordinary chat, its other model calls included.
    assert (await routed.run("open", model_strategy="local_only"))[2] == ["home"]
    routed.state.child_model = "cheap"
    assert (await routed.run("open", status="error", model_strategy="local_only"))[2] == []
    assert (await routed.run("open", model_strategy="performance"))[2] == ["strong"]


@pytest.mark.asyncio
async def test_the_default_strategy_yields_to_every_explicit_choice(routed):
    set_app_config(_config(strategy="performance"))
    assert (await routed.run("t"))[0] == "strong"
    # The agent's own model is a preference; a strategy the user picks outranks it.
    routed.agent.model = "cheap"
    model, choice, _ = await routed.run("t")
    assert (model, choice["reason"]) == ("cheap", "preferred")
    assert (await routed.run("t", model_strategy="economy"))[0] == "home"
    assert await routed.run("t", model_name="middle") == ("middle", None, ["middle"])
    assert await routed.run("t", model_strategy="manual") == ("cheap", None, ["cheap"])

    async def refused(**context):
        with pytest.raises(AgentRunError) as error:
            await routed.runs.start(thread_id="t", input={"messages": [{"role": "user", "content": "x"}]}, context=context)
        assert error.value.status_code == 400
        return str(error.value)

    assert "custom" in await refused(model_strategy="custom")
    assert "cannot be combined" in await refused(model_strategy="auto", model_name="cheap", model_selection_requested="cheap")
    # Switched off, the strategies are gone and the default no longer applies.
    set_app_config(_config(enabled=False, strategy="performance"))
    assert "not available" in await refused(model_strategy="auto")
    routed.agent.model = None
    assert (await routed.run("t"))[:2] == ("middle", None)


@pytest.mark.asyncio
async def test_a_client_cannot_pin_the_routing_itself(routed):
    from app.gateway.services import merge_run_context_overrides, strip_internal_context_keys
    from vassilflow.runtime.context_keys import MODEL_ROUTING_CONTEXT_KEY
    from vassilflow.runtime.runs.worker import _build_runtime_context

    forged = {MODEL_ROUTING_CONTEXT_KEY: {"strategy": "performance"}}
    config = {"context": dict(forged), "configurable": dict(forged)}
    merge_run_context_overrides(config, dict(forged))
    strip_internal_context_keys(config)
    assert MODEL_ROUTING_CONTEXT_KEY not in config["context"] and MODEL_ROUTING_CONTEXT_KEY not in config["configurable"]
    assert MODEL_ROUTING_CONTEXT_KEY not in _build_runtime_context("t", "r", dict(forged))


def test_the_assembly_builds_the_chosen_model(monkeypatch):
    """The production lead assembly follows the pin, with the caller's own permissions."""
    from vassilflow.agents.lead_agent import agent as lead
    from vassilflow.runtime.context_keys import MODEL_ROUTING_CONTEXT_KEY

    built = []
    monkeypatch.setattr(lead, "create_chat_model", lambda name=None, **kwargs: built.append(name) or object())
    monkeypatch.setattr(lead, "create_agent", lambda **kwargs: kwargs)
    monkeypatch.setattr(lead, "build_middlewares", lambda *args, **kwargs: [])
    monkeypatch.setattr(lead, "apply_prompt_template", lambda **kwargs: "system prompt")
    monkeypatch.setattr(lead, "_load_enabled_available_skills", lambda *args, **kwargs: [])
    monkeypatch.setattr(lead, "load_agent_config", lambda *args, **kwargs: None)
    monkeypatch.setattr("vassilflow.tools.get_available_tools", lambda **kwargs: [])
    roles = {"user": {"models": {"allow": ["middle", "cheap"]}}}
    authorization = {"enabled": True, "default_role": "user", "provider": {"use": "vassilflow.authz.rbac:RbacAuthorizationProvider", "config": {"roles": roles}}}
    config = {"context": {"user_role": "user", MODEL_ROUTING_CONTEXT_KEY: {"strategy": "performance", "requested": True}}}
    assembled = lead.assemble_lead_agent(config, app_config=_config(authorization=authorization))
    assert assembled.effective_model == assembled.model_choice.model == config["metadata"]["model_name"] == "middle"
    assert built == ["middle"]
    assert {row["model"] for row in assembled.model_choice.considered} == {"middle", "cheap"}
