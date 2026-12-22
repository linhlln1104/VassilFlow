"""Progress guard for the lead agent.

Three failure modes of long runs are not covered by loop detection, which only
sees identical tool-call sets:

* **Step budget.** LangGraph counts graph supersteps, not model calls. Every
  ``before_model``/``after_model`` middleware hook is its own node, so one model
  call costs roughly a dozen steps and a ``recursion_limit`` of 1000 allows only
  about 80 model calls. A run that reaches the limit raises
  ``GraphRecursionError`` and leaves no report. The guard measures the steps one
  model call costs, warns the model while a few calls remain, and turns the last
  call into a report: any tool call in that response is removed, and the run
  records ``stop_reason=step_budget_capped`` so the run is shown as stopped, not
  completed.
* **Research stall.** Many different reads and searches in a row never trip the
  identical-call detector. The guard counts consecutive exploration calls since
  the last producing action, counts re-reads that returned unchanged content,
  and tells the model once per level (``nudge``) or only records it
  (``observe``). It never stops a run: valid research continues.
* **Degenerate argument repetition.** A model that falls into a generation loop
  writes the same text again and again into one argument until its output
  limit. The guard rejects such a call with a structured tool error, before the
  tool runs, so the model regenerates the call.

The guard uses only ``wrap_model_call`` and ``wrap_tool_call``. It adds no graph
node and therefore costs no step itself. Notices are request-only messages and
are never written to state.
"""

from __future__ import annotations

import hashlib
import logging
import threading
from collections import OrderedDict
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any, override

from langchain.agents.middleware import AgentMiddleware
from langchain.agents.middleware.types import ModelCallResult, ModelRequest, ModelResponse
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.errors import GraphBubbleUp
from langgraph.prebuilt.tool_node import ToolCallRequest
from langgraph.types import Command

from vassilflow.agents.middlewares.model_response import is_empty_stop_response
from vassilflow.agents.middlewares.tool_call_metadata import clone_ai_message_with_tool_calls
from vassilflow.config.progress_guard_config import ArgumentRepetitionConfig, ProgressGuardConfig
from vassilflow.runtime.events.catalog import MIDDLEWARE_PROGRESS_GUARD_TAG
from vassilflow.utils.custom_events import aemit_custom_event, emit_custom_event

logger = logging.getLogger(__name__)

STEP_BUDGET_CAPPED_STOP_REASON = "step_budget_capped"
PROGRESS_GUARD_MESSAGE_NAME = "progress_guard_notice"
PROGRESS_GUARD_KEY = "progress_guard"
PROGRESS_GUARD_EVENT_TYPE = "progress_guard"
_INVOCATION_METADATA_KEY = "vassilflow_graph_invocation_id"
# LangGraph's per-task scratchpad, the source of its ``RemainingSteps`` value.
_SCRATCHPAD_KEY = "__pregel_scratchpad"
_MAX_SEEN_RESULTS = 512
_MAX_LISTED_REREADS = 3

_WRAP_UP_NOTICE = (
    "[Progress guard] About {calls} model call(s) remain before this run reaches its step limit. "
    "Finish the change in progress, avoid starting new exploration, and prepare to report. "
    "Your report must separate what is done and verified, what is done but not verified, and what remains."
)
_FINAL_NOTICE = (
    "[Progress guard] This is the last model call of this run; tools are unavailable. "
    "Write the final report now in the user's language: what was completed and how it was verified, "
    "what was changed but not verified, what remains, and the next step. Do not claim that unfinished or unverified work is complete."
)
_FINAL_APPENDIX = "[The run reached its step budget. Tool calls in this response were not executed.]"
_STALL_NOTICE = (
    "[Progress guard] The last {streak} tool calls only read or searched{rereads}. "
    "If you already know enough, act now: make the smallest concrete change, run a check, or state what blocks you. "
    "If the request is research only, summarize what you found before searching further. "
    "Rely on what you already read instead of reading unchanged files again."
)
_STALL_ESCALATED_NOTICE = (
    "[Progress guard] {streak} consecutive read or search calls without a change, a check or a report. "
    "Stop exploring. In your next step either make a concrete change toward the request, delegate one narrowly scoped "
    "research question to a subagent if that tool is available, or tell the user what blocks you and what you found so far."
)
_REPETITION_REJECTION = (
    "[Progress guard: call rejected] The '{argument}' argument of this {tool} call ends with the same {period}-character text "
    "repeated {repeats} times ({coverage}% of the argument). This usually means generation got stuck in a loop, so the call "
    "was not executed. Regenerate the call without the repetition. If repeated content is really intended, produce it with a "
    "script or a loop instead of writing literal copies."
)


@dataclass(frozen=True)
class RepeatedTail:
    """A repeated unit found at the end of a string argument."""

    period: int
    repeats: int
    coverage: float


def find_repeated_tail(text: str, config: ArgumentRepetitionConfig) -> RepeatedTail | None:
    """Return the shortest unit that the end of ``text`` repeats, when it is degenerate.

    The suffix of length ``span + period`` is ``period``-periodic exactly when
    ``text[n - span:] == text[n - span - period: n - period]``. One slice
    comparison per candidate period therefore decides it, and the comparison
    stops at the first mismatch. A tail cut in the middle of a unit, as an output
    limit leaves it, is still periodic.
    """
    n = len(text)
    if n < config.min_chars:
        return None
    needed = max(int(config.min_coverage * n), 1)
    for period in range(1, min(config.max_period, n // config.min_repeats) + 1):
        span = max(period * (config.min_repeats - 1), needed - period)
        if span + period > n:
            continue
        if text[n - span :] != text[n - span - period : n - period]:
            continue
        unit = text[n - period :]
        if len({char for char in unit if not char.isspace()}) < config.min_distinct_chars:
            # Separators, padding and table rules repeat by design. A longer unit
            # made of the same characters cannot pass either.
            continue
        # Extend to the full periodic suffix for an accurate report.
        while span + 2 * period <= n and text[n - span - 2 * period : n - span - period] == text[n - span - period : n - span]:
            span += period
        covered = span + period
        return RepeatedTail(period=period, repeats=covered // period, coverage=covered / n)
    return None


def _iter_string_args(value: Any, path: str = "") -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    if isinstance(value, str):
        found.append((path or "argument", value))
    elif isinstance(value, dict):
        for key, child in value.items():
            found.extend(_iter_string_args(child, f"{path}.{key}" if path else str(key)))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            found.extend(_iter_string_args(child, f"{path}[{index}]"))
    return found


def _content_fingerprint(content: Any) -> str:
    if isinstance(content, str):
        data = content
    else:
        try:
            import json

            data = json.dumps(content, sort_keys=True, default=str, ensure_ascii=False)
        except Exception:
            data = repr(content)
    return hashlib.sha256(data.encode("utf-8", "surrogatepass")).hexdigest()


def _call_key(name: str, args: Any) -> str:
    if isinstance(args, dict):
        args = {key: value for key, value in args.items() if key != "description"}
    return f"{name}:{_content_fingerprint(args)}"


def _call_label(name: str, args: Any) -> str:
    if isinstance(args, dict):
        for key in ("path", "file_path", "pattern", "query", "url"):
            value = args.get(key)
            if isinstance(value, str) and value:
                return f"{name} {value[:120]}"
    return name


@dataclass
class _ModelCalls:
    first_step: int | None = None
    steps: list[int] = field(default_factory=list)
    wrap_up_announced: bool = False
    final_applied: bool = False


@dataclass
class _Research:
    streak: int = 0
    redundant: int = 0
    reread_labels: list[str] = field(default_factory=list)
    notified_level: int = 0
    pending_notice: str | None = None
    seen: OrderedDict[str, str] = field(default_factory=OrderedDict)


class ProgressGuardMiddleware(AgentMiddleware):
    """Step-budget wrap-up, research-stall notices and repeated-argument rejection."""

    def __init__(self, config: ProgressGuardConfig) -> None:
        super().__init__()
        self.config = config
        self._explore_tools = frozenset(config.research_stall.explore_tools)
        self._neutral_tools = frozenset(config.research_stall.neutral_tools)
        self._lock = threading.Lock()
        # The lead agent's middleware instance can be shared by concurrent runs.
        self._model_calls: OrderedDict[tuple[str, str, str], _ModelCalls] = OrderedDict()
        self._research: OrderedDict[tuple[str, str], _Research] = OrderedDict()

    @classmethod
    def from_config(cls, config: ProgressGuardConfig) -> ProgressGuardMiddleware:
        return cls(config)

    def release_policy_parameters(self) -> dict[str, object]:
        """Return the JSON-safe policy that changes run behaviour."""
        return {
            "step_budget": self.config.step_budget.model_dump(mode="json"),
            "research_stall": self.config.research_stall.model_dump(mode="json"),
            "argument_repetition": self.config.argument_repetition.model_dump(mode="json"),
            "stop_reason": STEP_BUDGET_CAPPED_STOP_REASON,
            "final_call_strips_tool_calls": True,
        }

    # ------------------------------------------------------------------ scopes

    @staticmethod
    def _runnable_config() -> dict[str, Any]:
        try:
            from langgraph.config import get_config

            config = get_config()
        except Exception:
            return {}
        return config if isinstance(config, dict) else {}

    @staticmethod
    def _context(runtime: Any) -> dict[str, Any]:
        context = getattr(runtime, "context", None)
        return context if isinstance(context, dict) else {}

    def _run_key(self, runtime: Any) -> tuple[str, str]:
        context = self._context(runtime)
        return str(context.get("thread_id") or "default"), str(context.get("run_id") or "default")

    def _bounded(self, mapping: OrderedDict, key: Any, factory: Callable[[], Any]) -> Any:
        value = mapping.get(key)
        if value is None:
            value = factory()
            mapping[key] = value
        mapping.move_to_end(key)
        while len(mapping) > self.config.max_tracked_runs:
            mapping.popitem(last=False)
        return value

    # ------------------------------------------------------------- step budget

    @staticmethod
    def _invocation_step(config: dict[str, Any], metadata: dict[str, Any], limit: Any) -> Any:
        """The step within this invocation, counted against ``limit``.

        ``langgraph_step`` keeps counting over all runs of a checkpointed thread,
        while the limit applies to each invocation. The scratchpad holds the step
        at which this invocation stops.
        """
        step = metadata.get("langgraph_step")
        configurable = config.get("configurable")
        scratchpad = configurable.get(_SCRATCHPAD_KEY) if isinstance(configurable, dict) else None
        stop = getattr(scratchpad, "stop", None)
        if isinstance(stop, int) and isinstance(step, int) and isinstance(limit, int):
            return limit - (stop - step)
        return step

    def _step_budget_plan(self, request: ModelRequest) -> tuple[str | None, bool, dict[str, Any] | None]:
        """Return ``(notice, final, event)`` for this model call."""
        budget = self.config.step_budget
        if not budget.enabled:
            return None, False, None
        config = self._runnable_config()
        limit = config.get("recursion_limit")
        metadata = config.get("metadata") if isinstance(config.get("metadata"), dict) else {}
        step = self._invocation_step(config, metadata, limit)
        if not isinstance(limit, int) or isinstance(limit, bool) or not isinstance(step, int) or isinstance(step, bool) or limit <= 0:
            return None, False, None
        thread_id, run_id = self._run_key(request.runtime)
        key = (thread_id, run_id, str(metadata.get(_INVOCATION_METADATA_KEY) or "default"))
        with self._lock:
            calls = self._bounded(self._model_calls, key, _ModelCalls)
            if calls.first_step is None:
                calls.first_step = step
            if not calls.steps or calls.steps[-1] != step:
                # A retry of the same call runs this wrap again at the same step.
                calls.steps.append(step)
            if len(calls.steps) < 2 or calls.steps[-1] <= calls.steps[0]:
                # The step cost of a call depends on the middleware chain, so the
                # guard waits for one measured call instead of guessing. A guess
                # that is too high would cut a short run with a small limit.
                return None, False, None
            per_call = max((calls.steps[-1] - calls.steps[0]) / (len(calls.steps) - 1), 1.0)
            if limit / per_call < 2 * budget.wrap_up_model_calls:
                # A budget of a few calls is short by intent, for example a test or a
                # scripted run; it keeps the plain recursion limit.
                return None, False, None
            # After the last call the graph still runs that call's after-model hooks
            # and then every after-agent hook once. The after-model hooks cost less
            # than one call. The after-agent hooks are not measured, so the steps
            # before the first call, which include every before-agent hook, stand in
            # for them. A long hook chain with a small limit otherwise ends in a
            # recursion error right after the report.
            remaining_steps = limit - step - per_call - calls.first_step
            # Model calls that still fit after this one.
            calls_left = int(remaining_steps // per_call) if remaining_steps > 0 else 0
            final = calls.final_applied or calls_left < budget.final_model_calls
            if final:
                first_final = not calls.final_applied
                calls.final_applied = True
                event = {"kind": "step_budget_final", "remaining_model_calls": 1} if first_final else None
                return _FINAL_NOTICE, True, event
            if calls_left + 1 <= budget.wrap_up_model_calls:
                event = None
                if not calls.wrap_up_announced:
                    calls.wrap_up_announced = True
                    event = {"kind": "step_budget_wrap_up", "remaining_model_calls": calls_left + 1}
                return _WRAP_UP_NOTICE.format(calls=calls_left + 1), False, event
        return None, False, None

    @staticmethod
    def _append_text(content: Any, text: str) -> Any:
        if isinstance(content, str):
            return f"{content}\n\n{text}" if content.strip() else text
        if isinstance(content, list):
            return [*content, {"type": "text", "text": text}]
        return text

    def _strip_final_tool_calls(self, result: ModelCallResult) -> ModelCallResult:
        def strip(message: Any) -> Any:
            if isinstance(message, AIMessage) and message.tool_calls:
                return clone_ai_message_with_tool_calls(message, [], content=self._append_text(message.content, _FINAL_APPENDIX))
            return message

        if isinstance(result, AIMessage):
            return strip(result)
        if isinstance(result, ModelResponse):
            return ModelResponse(result=[strip(message) for message in result.result], structured_response=result.structured_response)
        inner = getattr(result, "model_response", None)
        if isinstance(inner, ModelResponse):
            try:
                result.model_response = ModelResponse(result=[strip(message) for message in inner.result], structured_response=inner.structured_response)
            except Exception:
                logger.warning("Progress guard could not strip tool calls from an extended model response", exc_info=True)
        return result

    # ---------------------------------------------------------- research stall

    def _take_stall_notice(self, runtime: Any) -> str | None:
        if not self.config.research_stall.enabled or self.config.research_stall.mode != "nudge":
            return None
        with self._lock:
            research = self._research.get(self._run_key(runtime))
            if research is None or research.pending_notice is None:
                return None
            notice, research.pending_notice = research.pending_notice, None
            return notice

    def _restore_stall_notice(self, runtime: Any, notice: str | None) -> None:
        if notice is None:
            return
        with self._lock:
            research = self._research.get(self._run_key(runtime))
            if research is not None and research.pending_notice is None:
                research.pending_notice = notice

    def _observe_tool(self, request: ToolCallRequest, result: Any) -> dict[str, Any] | None:
        stall = self.config.research_stall
        if not stall.enabled:
            return None
        tool_call = request.tool_call if isinstance(request.tool_call, dict) else {}
        name = str(tool_call.get("name") or "")
        if not name or name in self._neutral_tools:
            return None
        args = tool_call.get("args")
        with self._lock:
            research = self._bounded(self._research, self._run_key(request.runtime), _Research)
            if name not in self._explore_tools:
                # Any other action (write, edit, command, delegation, report) ends the streak.
                research.streak = 0
                research.redundant = 0
                research.reread_labels = []
                research.notified_level = 0
                research.pending_notice = None
                return None
            research.streak += 1
            if isinstance(result, ToolMessage) and result.status != "error":
                key = _call_key(name, args)
                fingerprint = _content_fingerprint(result.content)
                if research.seen.get(key) == fingerprint:
                    research.redundant += 1
                    label = _call_label(name, args)
                    if label not in research.reread_labels:
                        research.reread_labels.append(label)
                research.seen[key] = fingerprint
                research.seen.move_to_end(key)
                while len(research.seen) > _MAX_SEEN_RESULTS:
                    research.seen.popitem(last=False)
            level = 0
            if research.streak >= stall.escalate_after:
                level = 2
            elif research.streak >= stall.nudge_after or research.redundant >= stall.redundant_reads_nudge:
                level = 1
            if level <= research.notified_level:
                return None
            research.notified_level = level
            if level == 2:
                notice = _STALL_ESCALATED_NOTICE.format(streak=research.streak)
            else:
                rereads = ""
                if research.redundant:
                    listed = "; ".join(research.reread_labels[:_MAX_LISTED_REREADS])
                    rereads = f", and {research.redundant} of them returned content unchanged since an earlier call in this run ({listed})"
                notice = _STALL_NOTICE.format(streak=research.streak, rereads=rereads)
            if stall.mode == "nudge":
                research.pending_notice = notice
            return {"kind": "research_stall", "level": level, "streak": research.streak, "redundant_reads": research.redundant, "mode": stall.mode}

    # ------------------------------------------------------ argument repetition

    def _check_arguments(self, request: ToolCallRequest) -> tuple[ToolMessage, dict[str, Any]] | None:
        repetition = self.config.argument_repetition
        if not repetition.enabled:
            return None
        tool_call = request.tool_call if isinstance(request.tool_call, dict) else {}
        call_id = tool_call.get("id")
        if not isinstance(call_id, str) or not call_id:
            return None
        name = str(tool_call.get("name") or "tool")
        for argument, value in _iter_string_args(tool_call.get("args")):
            tail = find_repeated_tail(value, repetition)
            if tail is None:
                continue
            coverage = round(tail.coverage * 100)
            details = {"blocked": True, "reason": "degenerate_argument_repetition", "argument": argument, "period": tail.period, "repeats": tail.repeats, "coverage": tail.coverage}
            message = ToolMessage(
                content=_REPETITION_REJECTION.format(argument=argument, tool=name, period=tail.period, repeats=tail.repeats, coverage=coverage),
                tool_call_id=call_id,
                name=name,
                status="error",
                additional_kwargs={PROGRESS_GUARD_KEY: details},
            )
            event = {"kind": "argument_repetition", "tool": name, "period": tail.period, "repeats": tail.repeats, "coverage": coverage}
            return message, event
        return None

    # ----------------------------------------------------------- observability

    def _record(self, runtime: Any, hook: str, event: dict[str, Any]) -> None:
        journal = self._context(runtime).get("__run_journal")
        if journal is None:
            return
        try:
            journal.record_middleware(MIDDLEWARE_PROGRESS_GUARD_TAG, name=type(self).__name__, hook=hook, action=str(event.get("kind")), changes=dict(event))
        except Exception:
            logger.warning("Failed to record middleware:progress_guard event", exc_info=True)

    @staticmethod
    def _stream_payload(event: dict[str, Any]) -> dict[str, Any]:
        return {"type": PROGRESS_GUARD_EVENT_TYPE, **event}

    def _emit(self, runtime: Any, hook: str, event: dict[str, Any] | None) -> None:
        if event is None:
            return
        self._record(runtime, hook, event)
        try:
            from langgraph.config import get_stream_writer

            emit_custom_event(self._stream_payload(event), writer=get_stream_writer())
        except GraphBubbleUp:
            raise
        except Exception:
            logger.debug("Failed to emit progress_guard event", exc_info=True)

    async def _aemit(self, runtime: Any, hook: str, event: dict[str, Any] | None) -> None:
        if event is None:
            return
        self._record(runtime, hook, event)
        try:
            from langgraph.config import get_stream_writer

            await aemit_custom_event(self._stream_payload(event), writer=get_stream_writer())
        except GraphBubbleUp:
            raise
        except Exception:
            logger.debug("Failed to emit progress_guard event", exc_info=True)

    def _mark_capped(self, runtime: Any) -> None:
        context = getattr(runtime, "context", None)
        if isinstance(context, dict) and not context.get("stop_reason"):
            context["stop_reason"] = STEP_BUDGET_CAPPED_STOP_REASON

    # ------------------------------------------------------------------ wraps

    def _prepare_model_request(self, request: ModelRequest) -> tuple[ModelRequest, str | None, bool, dict[str, Any] | None]:
        budget_notice, final, event = self._step_budget_plan(request)
        stall_notice = None if final else self._take_stall_notice(request.runtime)
        notices = [notice for notice in (stall_notice, budget_notice) if notice]
        if not notices:
            return request, stall_notice, final, event
        injected = [HumanMessage(content=notice, name=PROGRESS_GUARD_MESSAGE_NAME) for notice in notices]
        return request.override(messages=[*request.messages, *injected]), stall_notice, final, event

    def _finish_model_call(self, request: ModelRequest, response: ModelCallResult, stall_notice: str | None, final: bool) -> ModelCallResult:
        if is_empty_stop_response(response):
            self._restore_stall_notice(request.runtime, stall_notice)
        if final:
            self._mark_capped(request.runtime)
            response = self._strip_final_tool_calls(response)
        return response

    @override
    def wrap_model_call(self, request: ModelRequest, handler: Callable[[ModelRequest], ModelResponse]) -> ModelCallResult:
        if not self.config.enabled:
            return handler(request)
        prepared, stall_notice, final, event = self._prepare_model_request(request)
        self._emit(request.runtime, "wrap_model_call", event)
        try:
            response = handler(prepared)
        except Exception:
            self._restore_stall_notice(request.runtime, stall_notice)
            raise
        return self._finish_model_call(request, response, stall_notice, final)

    @override
    async def awrap_model_call(self, request: ModelRequest, handler: Callable[[ModelRequest], Awaitable[ModelResponse]]) -> ModelCallResult:
        if not self.config.enabled:
            return await handler(request)
        prepared, stall_notice, final, event = self._prepare_model_request(request)
        await self._aemit(request.runtime, "wrap_model_call", event)
        try:
            response = await handler(prepared)
        except Exception:
            self._restore_stall_notice(request.runtime, stall_notice)
            raise
        return self._finish_model_call(request, response, stall_notice, final)

    @override
    def wrap_tool_call(self, request: ToolCallRequest, handler: Callable[[ToolCallRequest], ToolMessage | Command]) -> ToolMessage | Command:
        if not self.config.enabled:
            return handler(request)
        blocked = self._check_arguments(request)
        if blocked is not None:
            message, event = blocked
            self._emit(request.runtime, "wrap_tool_call", event)
            return message
        result = handler(request)
        self._emit(request.runtime, "wrap_tool_call", self._observe_tool(request, result))
        return result

    @override
    async def awrap_tool_call(self, request: ToolCallRequest, handler: Callable[[ToolCallRequest], Awaitable[ToolMessage | Command]]) -> ToolMessage | Command:
        if not self.config.enabled:
            return await handler(request)
        blocked = self._check_arguments(request)
        if blocked is not None:
            message, event = blocked
            await self._aemit(request.runtime, "wrap_tool_call", event)
            return message
        result = await handler(request)
        await self._aemit(request.runtime, "wrap_tool_call", self._observe_tool(request, result))
        return result
