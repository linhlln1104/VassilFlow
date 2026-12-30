"""Perform the reminders and checks that a harness picked in ``hooks.json``.

The host owns every action here; the harness only chooses among them (see
``vassilflow.harness_search.hooks``). A reminder is added to a tool result. A
check before the end looks for a file or runs a script of the harness in the
offline container, and sends the agent back when it fails, at most
``MAX_HOLDS`` times in a run. A check that cannot run holds nobody back.
"""

from __future__ import annotations

import asyncio
import logging
import threading
from collections.abc import Awaitable, Callable, Mapping
from pathlib import Path
from typing import Any, override

from langchain.agents import AgentState
from langchain.agents.middleware import AgentMiddleware
from langchain.agents.middleware.types import ToolCallRequest, hook_config
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.runtime import Runtime
from langgraph.types import Command
from vassilflow_extension_api import ContentKind, canonical_hash, provenance_kwargs

from vassilflow.agents.middlewares.model_response import has_tool_call_intent
from vassilflow.agents.middlewares.tool_transform_meta import append_tool_transform
from vassilflow.config.paths import VIRTUAL_PATH_PREFIX
from vassilflow.harness_search import hooks, overlay

logger = logging.getLogger(__name__)

# Host-written marks of an answer that a limit or a fault ended; see the todo guard.
_ENDED = ("vassilflow_error_fallback", "model_length_termination", "safety_termination")
_MAX_OUTPUT = 2000


class HarnessHooksMiddleware(AgentMiddleware[AgentState]):
    def __init__(self, rules: hooks.Hooks, *, image: str | None = None) -> None:
        super().__init__()
        self._rules = rules
        self._image = image
        # One assembly serves one run.
        self._reminded: dict[int, int] = {}
        self._holds = 0

    def release_policy_parameters(self) -> dict[str, object]:
        return {"rules_hash": canonical_hash(repr(self._rules)), "max_reminders": hooks.MAX_REMINDERS, "max_holds": hooks.MAX_HOLDS, "runs_scripts": self._image is not None}

    # -- after a tool call ---------------------------------------------------------

    def _remind(self, request: ToolCallRequest, result: ToolMessage | Command) -> ToolMessage | Command:
        if not isinstance(result, ToolMessage) or not isinstance(result.content, str):
            return result
        name, args = str(request.tool_call.get("name")), request.tool_call.get("args")
        notes = []
        for index, rule in enumerate(self._rules.after_tool):
            if self._reminded.get(index, 0) < hooks.MAX_REMINDERS and rule.matches(name, args if isinstance(args, Mapping) else {}, failed=result.status == "error"):
                self._reminded[index] = self._reminded.get(index, 0) + 1
                notes.append(rule.remind)
        if not notes:
            return result
        extra = dict(result.additional_kwargs or {})
        append_tool_transform(extra, "harness_reminder", by="HarnessHooksMiddleware")
        return result.model_copy(update={"content": result.content + "".join(f"\n\n[harness reminder] {note}" for note in notes), "additional_kwargs": extra})

    @override
    def wrap_tool_call(self, request: ToolCallRequest, handler: Callable[[ToolCallRequest], ToolMessage | Command]) -> ToolMessage | Command:
        return self._remind(request, handler(request))

    @override
    async def awrap_tool_call(self, request: ToolCallRequest, handler: Callable[[ToolCallRequest], Awaitable[ToolMessage | Command]]) -> ToolMessage | Command:
        return self._remind(request, await handler(request))

    # -- before the end ------------------------------------------------------------

    def _wants_to_end(self, state: AgentState, runtime: Runtime) -> bool:
        if not self._rules.before_finish or self._holds >= hooks.MAX_HOLDS:
            return False
        context = getattr(runtime, "context", None)
        if isinstance(context, Mapping) and context.get("stop_reason"):
            return False
        last = next((message for message in reversed(state.get("messages") or []) if isinstance(message, AIMessage)), None)
        return last is not None and not has_tool_call_intent(last) and not any((last.additional_kwargs or {}).get(mark) for mark in _ENDED)

    def _failures(self, thread_data: Mapping[str, Any], cancelled: threading.Event) -> list[str]:
        from vassilflow.sandbox.project_runner import run_script
        from vassilflow.sandbox.script_tool import capture, describe, relative_args

        user_data = Path(str(thread_data.get("workspace_path"))).parent
        out = []
        for rule in self._rules.before_finish:
            if rule.file:
                path = user_data / rule.file
                if not path.is_file() or not path.stat().st_size:
                    out.append(f"{VIRTUAL_PATH_PREFIX}/{rule.file} is missing or empty. {rule.remind}")
            elif self._image is not None:
                try:
                    data, script = capture(user_data, overlay.script_virtual_path(rule.script), thread_data)
                    result = run_script(self._image, data, cancelled, script, relative_args(rule.args))
                except InterruptedError:
                    raise
                except Exception as error:
                    logger.warning("A harness check could not run: %s", type(error).__name__)
                    continue
                if result.exit_code:
                    out.append(f"{rule.script} failed. {rule.remind}\n{describe(result)[-_MAX_OUTPUT:]}")
        return out

    def _hold(self, failures: list[str]) -> dict[str, Any] | None:
        if not failures:
            return None
        self._holds += 1
        text = "The checks of your harness did not pass:\n\n" + "\n\n".join(f"- {failure}" for failure in failures) + "\n\nFix this in the files, then answer again."
        message = HumanMessage(content=text, name="harness_check", additional_kwargs={"hide_from_ui": True, **provenance_kwargs(ContentKind.MIDDLEWARE_INJECTION, "harness_check")})
        return {"messages": [message], "jump_to": "model"}

    @hook_config(can_jump_to=["model"])
    @override
    def after_model(self, state: AgentState, runtime: Runtime) -> dict[str, Any] | None:
        if not self._wants_to_end(state, runtime):
            return None
        return self._hold(self._failures(state.get("thread_data") or {}, threading.Event()))

    @hook_config(can_jump_to=["model"])
    @override
    async def aafter_model(self, state: AgentState, runtime: Runtime) -> dict[str, Any] | None:
        if not self._wants_to_end(state, runtime):
            return None
        cancelled = threading.Event()
        try:
            return self._hold(await asyncio.to_thread(self._failures, state.get("thread_data") or {}, cancelled))
        except asyncio.CancelledError:
            cancelled.set()
            raise


def harness_hooks_middleware(payload: object, *, image: str | None) -> HarnessHooksMiddleware | None:
    """The middleware for a run's pinned overlay, or None when its harness has no hooks."""
    text = payload.get("hooks") if isinstance(payload, Mapping) else None
    if not isinstance(text, str):
        return None
    try:
        return HarnessHooksMiddleware(hooks.parse(text), image=image)
    except hooks.HookError as error:
        logger.warning("Dropped the hooks of a harness: %s", error)
        return None
