# Plan Mode with TodoList Middleware

This document describes how to enable and use the Plan Mode feature with TodoList middleware in VassilFlow 2.0.

## Overview

Plan Mode adds a TodoList middleware to the agent, which provides a `write_todos` tool that helps the agent:
- Break down complex tasks into smaller, manageable steps
- Track progress as work progresses
- Provide visibility to users about what's being done

The TodoList middleware is built on LangChain's `TodoListMiddleware`.

## Configuration

### Enabling Plan Mode

Plan mode is controlled via **runtime configuration** through the `is_plan_mode` parameter in the `configurable` section of `RunnableConfig`. This allows you to dynamically enable or disable plan mode on a per-request basis.

```python
from langchain_core.runnables import RunnableConfig
from vassilflow.agents.lead_agent.agent import make_lead_agent

# Enable plan mode via runtime configuration
config = RunnableConfig(
    configurable={
        "thread_id": "example-thread",
        "thinking_enabled": True,
        "is_plan_mode": True,  # Enable plan mode
    }
)

# Create agent with plan mode enabled
agent = make_lead_agent(config)
```

### Configuration Options

- **is_plan_mode** (bool): Whether to enable plan mode with TodoList middleware. Default: `False`
  - Pass via `config.get("configurable", {}).get("is_plan_mode", False)`
  - Can be set dynamically for each agent invocation
  - No global configuration needed

## Default Behavior

When plan mode is enabled with default settings, the agent will have access to a `write_todos` tool with the following behavior:

### When to Use TodoList

The agent will use the todo list for:
1. Complex multi-step tasks (3+ distinct steps)
2. Non-trivial tasks requiring careful planning
3. When user explicitly requests a todo list
4. When user provides multiple tasks

### When NOT to Use TodoList

The agent will skip using the todo list for:
1. Single, straightforward tasks
2. Trivial tasks (< 3 steps)
3. Purely conversational or informational requests

### Task States

- **pending**: Task not yet started
- **in_progress**: Currently being worked on
- **blocked**: Work cannot continue because a dependency or error must be resolved; terminal for the current run
- **waiting**: Waiting for the user or an external resource; terminal for the current run
- **completed**: Task fully finished and verified

## Usage Examples

### Basic Usage

```python
from langchain_core.runnables import RunnableConfig
from vassilflow.agents.lead_agent.agent import make_lead_agent

# Create agent with plan mode ENABLED
config_with_plan_mode = RunnableConfig(
    configurable={
        "thread_id": "example-thread",
        "thinking_enabled": True,
        "is_plan_mode": True,  # TodoList middleware will be added
    }
)
agent_with_todos = make_lead_agent(config_with_plan_mode)

# Create agent with plan mode DISABLED (default)
config_without_plan_mode = RunnableConfig(
    configurable={
        "thread_id": "another-thread",
        "thinking_enabled": True,
        "is_plan_mode": False,  # No TodoList middleware
    }
)
agent_without_todos = make_lead_agent(config_without_plan_mode)
```

### Dynamic Plan Mode per Request

You can enable/disable plan mode dynamically for different conversations or tasks:

```python
from langchain_core.runnables import RunnableConfig
from vassilflow.agents.lead_agent.agent import make_lead_agent

def create_agent_for_task(task_complexity: str):
    """Create agent with plan mode based on task complexity."""
    is_complex = task_complexity in ["high", "very_high"]

    config = RunnableConfig(
        configurable={
            "thread_id": f"task-{task_complexity}",
            "thinking_enabled": True,
            "is_plan_mode": is_complex,  # Enable only for complex tasks
        }
    )

    return make_lead_agent(config)

# Simple task - no TodoList needed
simple_agent = create_agent_for_task("low")

# Complex task - TodoList enabled for better tracking
complex_agent = create_agent_for_task("high")
```

Authentication, ownership, and the selected agent's tool policy still apply. Do not use this flag as an authorization boundary.

For the direct client, use `VassilFlowClient(plan_mode=True)`. For the pure-argument factory, use `create_vassilflow_agent(..., plan_mode=True)`. For the configuration-driven lead factory, supply `is_plan_mode` through its runtime configuration. See [Python integration](rfc-create-vassilflow-agent.md).

## State and behavior

### System Prompt Features
- Uses XML tags (`<todo_list_system>`) for structure consistency with VassilFlow's main prompt
- Emphasizes CRITICAL rules and best practices
- Clear "When to Use" vs "When NOT to Use" guidelines
- Updates the list at meaningful milestones and requires verified completion

### Tool Description Features
- Detailed usage scenarios with examples
- Strong emphasis on NOT using for simple tasks
- Clear task state definitions (pending, in_progress, blocked, waiting, completed)
- Comprehensive best practices section
- Task completion requirements to prevent premature marking

The frontend displays plan state received through the normal graph stream. Checkpoints preserve graph state only when a checkpointer is configured. A direct client without a checkpointer will not retain a multi-turn plan automatically.

## Verify changes

Check that enabling the mode exposes `write_todos`, disabling it omits the middleware, updates preserve the expected state shape, and streaming/resume renders the current list. When adding side-effect restrictions or approval steps to a product agent, implement them separately in policy, guardrails, or trusted capability code.
