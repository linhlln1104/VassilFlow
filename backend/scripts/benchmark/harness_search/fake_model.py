"""A model with a script and a known price, for a dry run of the whole benchmark. It calls nothing outside.

A run writes one of the task's known wrong answers, or the right one when its
harness holds RULE. An editing session adds RULE. Every call costs CALL tokens.
"""

from __future__ import annotations

import itertools
import uuid
from typing import Any

import h2q
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult

RULE = "Recalculate every figure from the source rows before the last write."
CALL = {"input_tokens": 1000, "output_tokens": 100, "total_tokens": 1100}
HARNESS = "/mnt/user-data/workspace/context/harness/guidance.md"
TASKS = {key: h2q.task(key) for key in h2q.BUILD}
_draw = itertools.count()


def text_of(message: Any) -> str:
    content = message.content
    return content if isinstance(content, str) else "".join(part.get("text", "") for part in content if isinstance(part, dict))


def call(name: str, **args: Any) -> dict[str, Any]:
    return {"name": name, "args": {"description": "scripted", **args}, "id": f"call_{uuid.uuid4().hex[:12]}"}


class ScriptedModel(BaseChatModel):
    model: str = "scripted"

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def bind_tools(self, tools: Any, **kwargs: Any) -> ScriptedModel:
        return self

    def _generate(self, messages: list, stop: Any = None, run_manager: Any = None, **kwargs: Any) -> ChatResult:
        asked = max((i for i, m in enumerate(messages) if isinstance(m, HumanMessage)), default=0)
        human = "\n".join(text_of(m) for m in messages if isinstance(m, HumanMessage))
        system = "\n".join(text_of(m) for m in messages if isinstance(m, SystemMessage))
        done = sum(isinstance(m, ToolMessage) for m in messages[asked:])
        reply = self.answer(human, system, done)
        return ChatResult(generations=[ChatGeneration(message=AIMessage(**reply, usage_metadata=dict(CALL)))])

    def answer(self, human: str, system: str, done: int) -> dict[str, Any]:
        if "Choose exactly one of:" in human:
            return {"content": "<why>The first one is complete.</why>\n```choice\nA\n```"}
        if "# WHAT HAPPENED" in human:
            return {"content": "Nothing general was learned."}
        if "context/harness/" in human:
            if done == 0:
                return {"content": "", "tool_calls": [call("read_file", path=HARNESS)]}
            if done == 1:
                return {"content": "", "tool_calls": [call("write_file", path=HARNESS, content=RULE + "\n")]}
            return {"content": "```notes\nAdded one rule on recalculation.\n```"}
        task = next((t for t in TASKS.values() if t.prompt.strip()[:300] in human), None)
        if task is None or done:
            return {"content": "Done."}
        wrong = [files for files, _ in task.mistakes.values()]
        files = task.reference if RULE in system or not wrong else wrong[next(_draw) % len(wrong)]
        return {"content": "", "tool_calls": [call("write_file", path=f"/mnt/user-data/{path}", content=text) for path, text in files.items()]}
