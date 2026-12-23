"""Work items proposed from a conversation, through a capability of the current run.

The Gateway grants the capability to interactive chats of a signed-in owner when
the work board is on. It binds the owner and the conversation, so the tools take
neither from the model. A proposal runs nothing: the owner approves it on its
card, and no tool can do that for them.
"""

from __future__ import annotations

from typing import Any, Final, Protocol

from langchain.tools import tool
from langchain_core.tools import BaseTool
from pydantic import BaseModel, Field

from vassilflow.runtime.context_keys import WORK_CAPABILITY_CONTEXT_KEY
from vassilflow.tools.sync import make_sync_tool_wrapper
from vassilflow.tools.types import Runtime

# The name the tools use for the built-in agent.
DEFAULT_AGENT_ALIAS: Final[str] = "default"


class WorkCapability(Protocol):
    @property
    def guide(self) -> str: ...

    async def propose(self, request: dict[str, Any]) -> dict[str, Any]: ...

    async def check(self) -> dict[str, Any]: ...


def is_work_capability(capability: Any) -> bool:
    """Distinguish a host object from serialized data of the same shape."""
    return isinstance(getattr(capability, "guide", None), str) and callable(getattr(capability, "propose", None)) and callable(getattr(capability, "check", None))


def _capability(runtime: Runtime) -> WorkCapability | None:
    context = runtime.context if runtime is not None and isinstance(runtime.context, dict) else {}
    config = context.get("app_config")
    capability = context.get(WORK_CAPABILITY_CONTEXT_KEY)
    if context.get("is_subagent") or not getattr(getattr(config, "work_board", None), "enabled", False) or not is_work_capability(capability):
        return None
    return capability


_UNAVAILABLE = {"error": "The work board is unavailable in this run."}


class WorkPart(BaseModel):
    title: str = Field(description="Short title of this part")
    description: str = Field(description="What to do and what done means, complete enough for an agent that cannot see this conversation")
    agent: str = Field(default=DEFAULT_AGENT_ALIAS, description="Name of the agent that does this part")
    after: list[int] | None = Field(default=None, description="Numbers of the earlier parts (the first is 1) whose result this part needs or whose files it also edits. [] when it can start at once. Omit it to wait for all earlier parts")
    model: str | None = Field(default=None, description="A model for this part, only when the user asked for one")


@tool(parse_docstring=True)
async def propose_work(runtime: Runtime, title: str, goal: str, parts: list[WorkPart], reviewer: str | None = None, revises: str | None = None) -> dict[str, Any]:
    """Propose work for the user's agents. The user sees it as a card and approves, edits or drops it.

    Decide by the kind of work, in this order:

    1. Nothing is created or changed (a question, an explanation, advice, a look
       at something): answer. No task.
    2. The request does not say what will be different afterwards, such as "make
       it better": ask, do not guess.
    3. A change that is clear, small and easy to undo, and that nobody else needs
       to check (wording, a colour, a value, a line in a document, one simple
       file): do it yourself now. No task.
    4. Every other change: propose a task before you edit anything, also when one
       agent can do it. That is new behaviour, a bug that needs investigation, a
       change in how a program handles money, stock, permissions or stored data,
       and a change in several of its parts. Do not start it yourself, neither
       with your own tools nor with subagents. When a detail is open, choose what
       makes sense and write it into the task: the user can edit it on the card.

    What the user says about tasks comes first. They may ask for a task for
    something small, or tell you to do something large yourself; then do it now.

    After the approval the agents work outside this conversation, on a copy of
    its files. A reviewer checks every part and sends it back until it is
    right. The user then accepts the result, and only then are its files here.

    One task has one part: one agent does it, tests included. Use several parts
    only when each can be done and checked without the others, such as separate
    reports. Never split one feature into code, tests and documentation. Say in
    the descriptions what the user asked for, including limits and file names.
    Do not add a part for reviewing: that happens by itself.

    Then end your turn with one short sentence in the user's language that asks
    them to look at the card. Do not repeat the plan, do not say that work has
    started, and do not wait. Only the user can approve, on the card.

    Args:
        runtime: Injected runtime with the host's capability for this conversation.
        title: Short title of the whole item, in the user's language.
        goal: What the user wants, in their language, with everything they said that matters for it.
        parts: The parts in the order in which they build on each other.
        reviewer: Name of the agent that reviews; omit it for the default agent.
        revises: Key of a proposal from this conversation that still waits for approval, such as VF-3, when the user wants it changed. The new parts replace all of its parts.

    Returns:
        The proposed item, or an error that says what to change.
    """
    capability = _capability(runtime)
    if capability is None:
        return _UNAVAILABLE
    return await capability.propose({"title": title, "goal": goal, "parts": [part.model_dump() if isinstance(part, BaseModel) else dict(part) for part in parts], "reviewer": reviewer, "revises": revises})


@tool(parse_docstring=True)
async def check_work(runtime: Runtime) -> dict[str, Any]:
    """Read how the work items from this conversation stand: the state of every part, the last review and what waits for the user.

    Use it when the user asks about their work items. Their cards update by
    themselves, so never call it to wait for something.

    Args:
        runtime: Injected runtime with the host's capability for this conversation.

    Returns:
        The newest work items of this conversation.
    """
    capability = _capability(runtime)
    return _UNAVAILABLE if capability is None else await capability.check()


# The copy that ``work_tools`` binds must share this function with the original:
# the approval policy trusts the host's own callable, not a name.
propose_work.func = make_sync_tool_wrapper(propose_work.coroutine, propose_work.name)


def work_tools(capability: WorkCapability) -> list[BaseTool]:
    """The tools of a run with this capability; the proposal tool names the user's agents."""
    return [propose_work.model_copy(update={"description": f"{propose_work.description}\n\n{capability.guide}"}), check_work]
