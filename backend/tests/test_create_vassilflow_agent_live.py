"""Live integration tests for create_vassilflow_agent.

Verifies the factory produces a working LangGraph agent that can actually
process messages end-to-end with a real LLM.

Tests marked ``requires_llm`` call a real model, so they run only with
``VASSILFLOW_RUN_LIVE_TESTS=1`` and ``OPENAI_API_KEY`` set, and never in CI.
"""

import os
import uuid

import pytest
from langchain_core.tools import tool

requires_llm = pytest.mark.skipif(
    os.getenv("CI", "").lower() in ("true", "1") or os.getenv("VASSILFLOW_RUN_LIVE_TESTS") != "1" or not os.getenv("OPENAI_API_KEY"),
    reason="Live test: set VASSILFLOW_RUN_LIVE_TESTS=1 and OPENAI_API_KEY",
)


def _make_model():
    """Create a real chat model from environment variables."""
    from langchain_openai import ChatOpenAI

    kwargs = {}
    if os.getenv("E2E_BASE_URL"):
        kwargs["base_url"] = os.getenv("E2E_BASE_URL")

    return ChatOpenAI(
        model=os.getenv("E2E_MODEL_ID", "gpt-4o-mini"),
        api_key=os.getenv("OPENAI_API_KEY", ""),
        max_tokens=256,
        temperature=0,
        **kwargs,
    )


# ---------------------------------------------------------------------------
# 1. Minimal creation — model only, no features
# ---------------------------------------------------------------------------
@requires_llm
def test_minimal_agent_responds():
    """create_vassilflow_agent(model) produces a graph that returns a response."""
    from vassilflow.agents import create_vassilflow_agent

    model = _make_model()
    graph = create_vassilflow_agent(model, features=None, middleware=[])

    result = graph.invoke(
        {"messages": [("user", "Say exactly: pong")]},
        config={"configurable": {"thread_id": str(uuid.uuid4())}},
    )

    messages = result.get("messages", [])
    assert len(messages) >= 2
    last_msg = messages[-1]
    assert hasattr(last_msg, "content")
    assert len(last_msg.content) > 0


# ---------------------------------------------------------------------------
# 2. With custom tool — verifies tool injection and execution
# ---------------------------------------------------------------------------
@requires_llm
def test_agent_with_custom_tool():
    """Agent can invoke a user-provided tool and return the result."""
    from vassilflow.agents import create_vassilflow_agent

    @tool
    def add(a: int, b: int) -> int:
        """Add two numbers."""
        return a + b

    model = _make_model()
    graph = create_vassilflow_agent(model, tools=[add], middleware=[])

    result = graph.invoke(
        {"messages": [("user", "Use the add tool to compute 3 + 7. Return only the result.")]},
        config={"configurable": {"thread_id": str(uuid.uuid4())}},
    )

    messages = result.get("messages", [])
    # Should have: user msg, AI tool_call, tool result, AI final
    assert len(messages) >= 3
    last_content = messages[-1].content
    assert "10" in last_content


# ---------------------------------------------------------------------------
# 3. RuntimeFeatures mode — middleware chain runs without errors
# ---------------------------------------------------------------------------
@requires_llm
def test_features_mode_middleware_chain():
    """RuntimeFeatures assembles a working middleware chain that executes."""
    from vassilflow.agents import create_vassilflow_agent
    from vassilflow.agents.features import RuntimeFeatures

    model = _make_model()
    feat = RuntimeFeatures(sandbox=False, auto_title=False, memory=False)
    graph = create_vassilflow_agent(model, features=feat)

    result = graph.invoke(
        {"messages": [("user", "What is 2+2?")]},
        config={"configurable": {"thread_id": str(uuid.uuid4())}},
    )

    messages = result.get("messages", [])
    assert len(messages) >= 2
    last_content = messages[-1].content
    assert len(last_content) > 0
