"""Deterministic boundaries around model-assisted approval decisions."""

from __future__ import annotations

import functools
import hashlib
import inspect
import json
import marshal
import sys
from collections.abc import Mapping
from types import CodeType
from typing import Any

from vassilflow.config.hitl_approval_config import HitlApprovalConfig
from vassilflow.config.paths import VIRTUAL_PATH_PREFIX


def canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def digest(value: Any) -> str:
    return hashlib.sha256(canonical_json(value).encode()).hexdigest()


def resolve_mode(policy: HitlApprovalConfig, context: dict) -> str:
    mode = context.get("tool_approval_mode", policy.default_mode)
    if mode not in policy.allowed_modes:
        raise ValueError("Tool approval mode is not allowed by the deployment policy")
    return mode


def refused_unattended(policy: HitlApprovalConfig, name: str, *, workspace_only: bool = False) -> bool:
    """Whether every call of this tool is refused in a run that nobody watches.

    ``workspace_only`` is for a tool that changes nothing but the run's private
    copy of the files. Auto mode decides per call, so it never counts as refused.
    """
    if not policy.enabled:
        return False
    if name in policy.deny_tools or name in policy.always_ask_tools:
        return True
    if name in policy.allow_tools or policy.default_mode != "ask" or policy.non_interactive == "allow":
        return False
    return name in policy.tools or (policy.review_unknown_tools and not workspace_only)


def effective_outcome(verdict: dict) -> str:
    """A bare model 'allow' never substitutes for risk and authorization evidence."""
    if verdict.get("risk") == "critical" or verdict.get("outcome") == "deny":
        return "deny"
    if verdict.get("outcome") == "allow" and verdict.get("risk") in ("low", "medium") and verdict.get("authorization") in ("explicit", "implied"):
        return "allow"
    return "ask"


def tool_descriptor(tool: Any) -> dict:
    from vassilflow.tools.tool_provenance import tool_provenance_context

    schema = tool.tool_call_schema
    schema = schema if isinstance(schema, dict) else schema.model_json_schema()
    function = getattr(tool, "func", None) or getattr(tool, "coroutine", None)
    implementations = {name: _callable_implementation(getattr(tool, name, None), set()) for name in ("func", "coroutine") if getattr(tool, name, None) is not None}
    return {
        "name": tool.name,
        "source": tool_provenance_context(tool),
        "implementation": f"{getattr(function, '__module__', '')}:{getattr(function, '__qualname__', type(tool).__qualname__)}",
        "implementation_digest": digest(implementations) if implementations and all(value is not None for value in implementations.values()) else None,
        "schema": schema,
        "binding": (getattr(tool, "metadata", None) or {}).get("vassilflow_approval_binding"),
    }


def _callable_implementation(function: Any, seen: set[int]) -> dict | None:
    """Bind both execution paths and callable adapters without hashing mutable runtime state."""
    if id(function) in seen:
        return {"recursive": True}
    if len(seen) >= 32:
        return None
    seen = {*seen, id(function)}
    if isinstance(function, functools.partial):
        implementation = _callable_implementation(function.func, seen)
        try:
            arguments = digest({"args": function.args, "kwargs": function.keywords})
        except (TypeError, ValueError):
            return None
        return {"partial": implementation, "arguments": arguments} if implementation else None
    if inspect.ismethod(function):
        function = function.__func__
    code = getattr(function, "__code__", None)
    if not isinstance(code, CodeType):
        return None
    adapters = {}
    wrapped = getattr(function, "__wrapped__", None)
    if wrapped is not None:
        adapters["wrapped"] = _callable_implementation(wrapped, seen)
    for name, cell in zip(code.co_freevars, function.__closure__ or ()):
        try:
            value = cell.cell_contents
        except ValueError:
            continue
        if callable(value):
            adapters[name] = _callable_implementation(value, seen)
    if any(value is None for value in adapters.values()):
        return None
    return {"module": function.__module__, "name": function.__qualname__, "code": hashlib.sha256(marshal.dumps(code)).hexdigest(), "adapters": adapters}


def action_fingerprint(descriptor: dict, arguments: dict, policy_digest: str) -> str:
    return digest({"tool": descriptor, "arguments": arguments, "policy": policy_digest})


def is_routine_tool(descriptor: dict, tool: Any) -> bool:
    """Only concrete host implementations qualify; remote read-only hints do not."""
    if descriptor["source"].get("mcp_server") or descriptor["source"].get("namespace"):
        return False
    implementation = descriptor["implementation"]
    trusted = {
        "vassilflow.sandbox.tools:ls_tool",
        "vassilflow.sandbox.tools:glob_tool",
        "vassilflow.sandbox.tools:grep_tool",
        "vassilflow.sandbox.tools:read_file_tool",
        "vassilflow.tools.builtins.clarification_tool:ask_clarification_tool",
        "vassilflow.tools.builtins.task_tool:task_tool",
        "vassilflow.tools.builtins.view_image_tool:_view_image",
        "vassilflow.tools.builtins.present_file_tool:present_file_tool",
        # A proposal runs nothing: the owner approves it on its card.
        "vassilflow.tools.work_items:propose_work",
        "vassilflow.tools.work_items:check_work",
        # It hands on what the user wrote; what the agents then do has its own approvals.
        "vassilflow.tools.work_items:tell_work",
    }
    function = getattr(tool, "func", None) or getattr(tool, "coroutine", None)
    if implementation in trusted:
        return _is_host_implementation(implementation, function)
    if implementation == "vassilflow.skills.describe:build_describe_skill_tool.<locals>.describe_skill":
        # Reads the metadata of installed skills. Both execution paths must be the host's.
        builder = getattr(sys.modules.get("vassilflow.skills.describe"), "build_describe_skill_tool", None)
        inner = [code for code in getattr(getattr(builder, "__code__", None), "co_consts", ()) if isinstance(code, CodeType)]
        return all(any(code is getattr(getattr(tool, path, None), "__code__", None) for code in inner) for path in ("func", "coroutine"))
    if implementation == "vassilflow.tools.builtins.tool_search:build_tool_search_tool.<locals>.tool_search":
        builder = getattr(sys.modules.get("vassilflow.tools.builtins.tool_search"), "build_tool_search_tool", None)
        code = getattr(builder, "__code__", None)
        return code is not None and any(isinstance(inner, CodeType) and inner is getattr(function, "__code__", None) for inner in code.co_consts)
    if implementation == "vassilflow.community.cua.tools:build_computer_tools.<locals>.computer_request_takeover_tool":
        from vassilflow.computer.middleware import COMPUTER_TAKEOVER_BUILTIN_METADATA_KEY

        builder = getattr(sys.modules.get("vassilflow.community.cua.tools"), "build_computer_tools", None)
        code = getattr(builder, "__code__", None)
        metadata = getattr(tool, "metadata", None)
        return (
            getattr(tool, "name", None) == "computer_request_takeover"
            and isinstance(metadata, Mapping)
            and metadata.get(COMPUTER_TAKEOVER_BUILTIN_METADATA_KEY) is True
            and code is not None
            and any(isinstance(inner, CodeType) and inner.co_name == "computer_request_takeover_tool" and inner is getattr(function, "__code__", None) for inner in code.co_consts)
        )
    return False


def _is_host_implementation(implementation: str, function: Any) -> bool:
    module_name, symbol = implementation.split(":")
    # The defining module is already loaded when its tool is bound. Compare
    # the actual callable, never a claimed name/module/provenance label.
    original = getattr(sys.modules.get(module_name), symbol, None)
    original = getattr(original, "func", None) or getattr(original, "coroutine", None) or original
    return original is not None and function is original


_FILE_EDIT_TOOLS = frozenset({"vassilflow.sandbox.tools:write_file_tool", "vassilflow.sandbox.tools:str_replace_tool"})
# A deleted file is kept beside the thread, and the tool takes no other place.
_OFFLINE_TEST_TOOLS = frozenset({"vassilflow.sandbox.delete_tool:delete_file", "vassilflow.sandbox.project_tools:run_project_tests", "vassilflow.sandbox.project_page_tool:try_project_page", "vassilflow.sandbox.script_tool:run_python"})


def changes_only_the_workspace(descriptor: dict, tool: Any, arguments: Mapping[str, Any]) -> bool:
    """Whether this call can change nothing but the run's own thread files.

    The file tools also accept writable host mounts, so the path decides. The
    test runner, the page browser and the script runner work on a throwaway copy; the
    last saves files below workspace or outputs only. A shell or a remote tool never counts.
    """
    if descriptor["source"].get("mcp_server") or descriptor["source"].get("namespace"):
        return False
    implementation = descriptor["implementation"]
    if implementation in _FILE_EDIT_TOOLS:
        path = arguments.get("path")
        if not isinstance(path, str) or "\\" in path or not path.startswith(f"{VIRTUAL_PATH_PREFIX}/") or ".." in path.split("/"):
            return False
    elif implementation not in _OFFLINE_TEST_TOOLS:
        return False
    return _is_host_implementation(implementation, getattr(tool, "func", None) or getattr(tool, "coroutine", None))


_WEB_LOOKUP_TOOLS = frozenset({"web_search", "web_fetch", "image_search"})


def is_web_lookup(descriptor: dict, tool: Any) -> bool:
    """Whether the tool is one of the host's own that only look something up on the web."""
    if descriptor["source"].get("mcp_server") or descriptor["source"].get("namespace") or descriptor["name"] not in _WEB_LOOKUP_TOOLS:
        return False
    implementation = descriptor["implementation"]
    return implementation.startswith("vassilflow.community.") and _is_host_implementation(implementation, getattr(tool, "func", None) or getattr(tool, "coroutine", None))


def web_grant_fingerprint(policy_digest: str) -> str:
    """One grant for all lookups of a thread, whatever their words and addresses. A changed policy ends it."""
    return digest({"grant": "web_lookup", "policy": policy_digest})


def permits_thread_grant(descriptor: dict) -> bool:
    # A logical MCP server name alone cannot bind a grant to a connection.
    return bool(descriptor.get("implementation_digest")) and (not descriptor["source"].get("mcp_server") or isinstance(descriptor.get("binding"), str))
