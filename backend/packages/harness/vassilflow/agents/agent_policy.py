"""Resolve and apply Agent capability policies to assembled tools."""

from __future__ import annotations

from collections.abc import Iterable
from typing import TYPE_CHECKING

from langchain_core.tools import BaseTool

from vassilflow.config.agent_contract import (
    AgentRuntimePolicy,
    serialize_agent_runtime_policy,
)
from vassilflow.tools.mcp_metadata import get_mcp_source, is_mcp_tool

if TYPE_CHECKING:
    from vassilflow.config.agents_config import AgentConfig
    from vassilflow.config.app_config import AppConfig
    from vassilflow.config.builtin_agents import BuiltinAgentDefinition


# Framework tools are inert unless their owning middleware/config enables them.
# Keeping this list explicit prevents MCP, ACP, skill-management, and future
# global tools from leaking through a custom Agent's tool-group boundary.
CUSTOM_AGENT_FRAMEWORK_TOOLS = frozenset(
    {
        "ask_clarification",
        "batch_status",
        "batch_task",
        "cancel_background_task",
        "cancel_batch",
        "check_work",
        "describe_skill",
        "history_read",
        "history_search",
        "inspect_run_status",
        "list_background_tasks",
        "list_project_documents",
        "list_uploaded_files",
        "manage_current_work",
        "memory_add",
        "memory_delete",
        "memory_get",
        "memory_search",
        "memory_update",
        "present_files",
        "present_shared_artifact",
        "propose_work",
        "read_batch_result",
        "read_project_document",
        "review_skill_package",
        "schedule_task",
        "search_project_documents",
        "stop_scheduled_task",
        "task",
        "task_note",
        "tell_work",
        "tool_search",
        "update_agent",
        "view_image",
        "write_todos",
    }
)


def _group_tool_names(groups: frozenset[str], app_config: AppConfig) -> set[str]:
    """Names of the tools that the selected tool groups own.

    ``get_available_tools`` applies the same groups to configured tools, to the
    computer tools and to extension tools.
    """

    from vassilflow.computer.policy import COMPUTER_TOOL_GROUP, COMPUTER_TOOL_NAMES
    from vassilflow.extensions import get_agent_build_extensions
    from vassilflow.extensions.plugin_tools import plugin_tool_name

    names = {tool.name for tool in app_config.tools if tool.group in groups}
    if COMPUTER_TOOL_GROUP in groups:
        names |= COMPUTER_TOOL_NAMES
    for _source, plugin in get_agent_build_extensions().plugins:
        names |= {plugin_tool_name(plugin.namespace, declaration.name) for declaration in plugin.tools if declaration.group in groups}
    return names


def resolve_agent_runtime_policy(
    *,
    agent_config: AgentConfig | None,
    builtin_agent: BuiltinAgentDefinition | None,
    app_config: AppConfig,
    bound_mcp_servers: Iterable[str] = (),
) -> AgentRuntimePolicy | None:
    """Build the effective policy from the canonical Agent definition.

    ``bound_mcp_servers`` names the servers of a verified ``mcp_agent_auth``
    binding: the operator approved them for this exact definition.
    """

    if builtin_agent is not None:
        return builtin_agent.to_runtime_policy()
    if agent_config is None or agent_config.tool_groups is None:
        return None

    groups = frozenset(agent_config.tool_groups)
    plugins = getattr(agent_config, "mcp_plugins", None)
    return AgentRuntimePolicy(
        allowed_tool_names=frozenset(_group_tool_names(groups, app_config) | CUSTOM_AGENT_FRAMEWORK_TOOLS),
        data_access=None,
        # Tool groups exclude MCP by default. Naming plugins is the explicit
        # opt-in, and the assembly has already narrowed MCP tools to them.
        allow_mcp_tools=bool(plugins),
        allow_plugin_mcp_tools=bool(plugins),
        bound_mcp_servers=frozenset(bound_mcp_servers),
    )


def filter_tools_by_agent_policy(
    tools: Iterable[BaseTool],
    policy: AgentRuntimePolicy | None,
) -> list[BaseTool]:
    """Filter the complete tool assembly using the Agent's exact allowlist."""

    values = list(tools)
    if policy is None:
        return values
    return [tool for tool in values if is_tool_allowed_by_agent_policy(tool, policy)]


def is_tool_allowed_by_agent_policy(
    tool: BaseTool | object,
    policy: AgentRuntimePolicy,
) -> bool:
    """Apply name and provenance constraints to one assembled tool."""

    name = getattr(tool, "name", None)
    is_mcp = is_mcp_tool(tool)
    if is_mcp and policy.allows_bound_mcp_server((get_mcp_source(tool) or {}).get("server_name")):
        return True
    if not policy.allows_tool_name(name, is_mcp=is_mcp):
        return False
    if is_mcp and not policy.allow_mcp_tools:
        return False
    if name == "invoke_acp_agent" and not policy.allow_acp_agents:
        return False
    return True


def inject_agent_runtime_policy(
    config: dict,
    policy: AgentRuntimePolicy | None,
) -> None:
    """Expose the server-owned policy to tools and delegated executions."""

    if policy is None:
        return
    serialized = serialize_agent_runtime_policy(policy)
    metadata = config.setdefault("metadata", {})
    metadata.update(serialized)

    context = config.setdefault("context", {})
    if isinstance(context, dict):
        context["agent_policy"] = dict(serialized)

    configurable = config.get("configurable")
    runtime = configurable.get("__pregel_runtime") if isinstance(configurable, dict) else None
    runtime_context = getattr(runtime, "context", None)
    if isinstance(runtime_context, dict):
        runtime_context["agent_policy"] = dict(serialized)
