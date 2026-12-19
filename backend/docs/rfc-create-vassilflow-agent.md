# Agent factory and direct Python integration

Status: the factory and feature-composition API are implemented. The historical RFC filename is retained for links. This document describes current signatures; earlier proposed client arguments are not a supported contract.

## Choose an entry point

| Entry point                                          | Use it for                                                                                 |
| ---------------------------------------------------- | ------------------------------------------------------------------------------------------ |
| `vassilflow.agents.factory.create_vassilflow_agent`  | Construct a graph from a model, tools, middleware, and feature flags                       |
| `vassilflow.agents.lead_agent.agent.make_lead_agent` | Compose the full configuration-driven lead/personal-agent runtime                          |
| `vassilflow.client.VassilFlowClient`                 | Synchronous in-process chat/stream plus management helpers using application configuration |
| Gateway                                              | Authenticated HTTP/SSE, run lifecycle, persistence, and frontend/channel integration       |

The harness package is [backend/packages/harness/vassilflow](../packages/harness/vassilflow/). Application-specific modules may depend on it; it must not import `app.*`.

## Factory example

This function accepts an already-created compatible chat model. It does not make a model request until the returned graph is invoked:

```python
from langchain_core.language_models import BaseChatModel
from langchain_core.tools import tool

# 用法 2：只改参数，不换实现
client = VassilFlowClient(config={"memory": {"max_facts": 50}})

# 用法 3：替换 middleware 实现
client = VassilFlowClient(features=RuntimeFeatures(auto_title=MyTitleMiddleware()))

# 用法 4：添加自定义 middleware
client = VassilFlowClient(extra_middleware=[MyAuditMiddleware()])

# 用法 5：纯 SDK（无 config.yaml）
client = VassilFlowClient(config={
    "models": [{"name": "gpt-4o", "use": "langchain_openai:ChatOpenAI", ...}],
    "tools": [{"name": "bash", "use": "vassilflow.sandbox.tools:bash_tool", "group": "bash"}],
    "memory": {"enabled": True},
})
```

内部实现：`final_config = deep_merge(file_config, code_config)`

### 3.2 `create_vassilflow_agent` — 内部工厂（不公开）

```python
def create_vassilflow_agent(
    model: BaseChatModel,
    tools: list[BaseTool] | None = None,
    *,
    system_prompt: str | None = None,
    middleware: list[AgentMiddleware] | None = None,
    features: RuntimeFeatures | None = None,
    state_schema: type | None = None,
    checkpointer: BaseCheckpointSaver | None = None,
    name: str = "default",
    subagent_runtime: SubagentRuntime | None = None,
) -> CompiledStateGraph:
    ...
```

`VassilFlowClient` 内部调用此函数。

直接集成需要原生子智能体时，调用方可以显式传入一个 `SubagentRuntime`。同一应用内的多个 graph 应复用同一实例，让 middleware 限制、`task` 工具、真实执行槽位和可选批处理 worker 共享同一份容量快照。这个参数不改变“纯参数工厂”边界：工厂不读取 YAML、不创建 SQL repository，也不启动后台 worker。

当 runtime 持有批处理 repository 时，调用方必须在构建 graph 前执行 `await runtime.start()`（或使用 `async with runtime`），并在应用停机时 `stop()`。直接工厂只绑定执行工具和 worker，不会自动挂载 Gateway 的 HTTP API 或前端面板。只使用普通 `task` 时不需要异步启停。

### 3.3 `RuntimeFeatures` — 内置 Middleware 替换

只做一件事：用自定义实例替换内置 middleware。不管配置参数（参数走 `config` dict）。

```python
@dataclass
class RuntimeFeatures:
    sandbox: bool | AgentMiddleware = True
    memory: bool | AgentMiddleware = False
    summarization: bool | AgentMiddleware = False
    subagent: bool | AgentMiddleware = False
    vision: bool | AgentMiddleware = False
    auto_title: bool | AgentMiddleware = False
```

| 值 | 含义 |
|---|---|
| `True` | 使用默认 middleware（参数从 config 读） |
| `False` | 关闭该功能 |
| `AgentMiddleware` 实例 | 替换整个实现 |

不再有 `MemoryOptions`、`TitleOptions` 等。参数调整走 `config` dict：

```python
# 改 memory 参数 → config
client = VassilFlowClient(config={"memory": {"max_facts": 50}})

# 换 memory 实现 → features
client = VassilFlowClient(features=RuntimeFeatures(memory=MyMemoryMiddleware()))

# 两者组合 — config 参数给默认 middleware，但 title 换实现
client = VassilFlowClient(
    config={"memory": {"max_facts": 50}},
    features=RuntimeFeatures(auto_title=MyTitleMiddleware()),
)
```

### 3.4 Middleware 链组装

不使用 priority 数字排序。按固定顺序 append 构建列表：

```python
def _resolve(spec, default_cls):
    """bool → 默认实现 / AgentMiddleware → 替换"""
    if isinstance(spec, AgentMiddleware):
        return spec
    return default_cls()

def _assemble_from_features(feat: RuntimeFeatures, config: AppConfig) -> tuple[list, list]:
    chain = []
    extra_tools = []

    if feat.sandbox:
        chain.append(_resolve(feat.sandbox, ThreadDataMiddleware))
        chain.append(UploadsMiddleware())
        chain.append(_resolve(feat.sandbox, SandboxMiddleware))

    chain.append(DanglingToolCallMiddleware())
    chain.append(ToolErrorHandlingMiddleware())


@tool
def add(left: int, right: int) -> int:
    """Add two integers."""
    return left + right


def build_agent(model: BaseChatModel):
    return create_vassilflow_agent(
        model=model,
        tools=[add],
        system_prompt="Answer arithmetic questions using the available tool.",
        features=RuntimeFeatures(sandbox=False),
        name="arithmetic",
    )
```

The factory accepts `model`, optional `tools`, and keyword arguments `system_prompt`, `middleware`, `features`, `extra_middleware`, `plan_mode`, `state_schema`, `checkpointer`, and `name`. It returns a compiled LangGraph graph and defaults to VassilFlow's `ThreadState`.

Factory assembly reads no YAML itself. Selected runtime components can still read global configuration or acquire infrastructure when invoked, particularly sandbox, memory, and delegated-task components. A config-free factory does not imply that every enabled feature is config-free at runtime.

## Feature composition

[RuntimeFeatures](../packages/harness/vassilflow/agents/features.py) defaults to sandbox and loop detection enabled. Memory, summarization, subagent delegation, vision, automatic title, guardrail, and token budget features default to disabled in this factory. These defaults differ from the full lead-agent runtime.

Most feature values accept `True`, `False`, or a middleware instance. Summarization and guardrail require a configured middleware instance when enabled; `True` alone raises an error because there is no parameter-free default implementation for those factory features.

`extra_middleware` inserts additional middleware into the automatically assembled chain. `Next` and `Prev` decorators position middleware relative to an anchor middleware type. Use [features.py](../packages/harness/vassilflow/agents/features.py) and [factory.py](../packages/harness/vassilflow/agents/factory.py) for ordering and validation details.

Passing `middleware=[...]` takes over the complete chain. It cannot be combined with `features` or a nonempty `extra_middleware`. Full takeover also means the automatic feature tools and safeguards are not assembled for you. Feature-injected tools are deduplicated by name, with explicitly supplied tools taking priority.

## Direct client

From the repository root, after installing backend dependencies and configuring a model:

```python
from langgraph.checkpoint.memory import InMemorySaver

from vassilflow.client import VassilFlowClient

client = VassilFlowClient(
    config_path="config.yaml",
    checkpointer=InMemorySaver(),
    subagent_enabled=False,
    plan_mode=False,
)
print(client.chat("Hello", thread_id="example-thread"))
```

This example performs a real model call. An explicit checkpointer is required to preserve multi-turn graph state between calls using the same thread ID; the client constructor defaults to no checkpointer.

Current client options include `model_name`, `thinking_enabled`, `subagent_enabled`, `plan_mode`, `agent_name`, `available_skills`, `middlewares`, and `environment`. It does **not** accept the old RFC's proposed `config`, `features`, or `extra_middleware` constructor arguments. Use the factory for that level of composition.

The direct client does not start Gateway or provide its HTTP authentication boundary. The embedding application owns identity, trusted configuration, lifecycle, and isolation. See [client.py](../packages/harness/vassilflow/client.py), [streaming](STREAMING.md), and the [architecture contract](ARCHITECTURE.md).
