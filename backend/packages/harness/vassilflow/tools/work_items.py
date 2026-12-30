"""Work items proposed from a conversation, through a capability of the current run.

The Gateway grants the capability to interactive chats of a signed-in owner when
the work board is on. It binds the owner and the conversation, so the tools take
neither from the model. A proposal runs nothing: the owner approves it on its
card, and no tool can do that for them. ``tell_work`` hands on what the owner
wrote themselves, so it needs no approval of its own.
"""

from __future__ import annotations

from typing import Any, Final, Protocol

from langchain.tools import tool
from langchain_core.messages import HumanMessage
from langchain_core.tools import BaseTool
from pydantic import BaseModel, Field

from vassilflow.agents.human_input import read_human_input_response
from vassilflow.runtime.context_keys import WORK_CAPABILITY_CONTEXT_KEY
from vassilflow.tools.sync import make_sync_tool_wrapper
from vassilflow.tools.types import Runtime
from vassilflow.utils.messages import get_original_user_content_text

# The name the tools use for the built-in agent.
DEFAULT_AGENT_ALIAS: Final[str] = "default"


class WorkCapability(Protocol):
    @property
    def guide(self) -> str: ...

    async def propose(self, request: dict[str, Any]) -> dict[str, Any]: ...

    async def check(self) -> dict[str, Any]: ...

    async def tell(self, request: dict[str, Any]) -> dict[str, Any]: ...


def is_work_capability(capability: Any) -> bool:
    """Distinguish a host object from serialized data of the same shape."""
    return isinstance(getattr(capability, "guide", None), str) and callable(getattr(capability, "propose", None)) and callable(getattr(capability, "check", None)) and callable(getattr(capability, "tell", None))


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
async def propose_work(runtime: Runtime, title: str, goal: str, parts: list[WorkPart] | None = None, team: str | None = None, reviewer: str | None = None, revises: str | None = None, builds_on: list[str] | None = None) -> dict[str, Any]:
    """Propose work for the user's agents. The user sees it as a card and approves, edits or drops it.

    Decide by the kind of work, in this order:

    1. Nothing is created or changed (a question, an explanation, advice, a look
       at something): answer. No task.
    2. The request does not say what will be different afterwards, such as "make
       it better": ask, do not guess.
    3. A change that is clear, small and easy to undo, and that nobody else needs
       to check (wording, a colour, a font, a value, a line in a document, one
       simple file): do it yourself now. No task. It stays small when the same
       correction goes into several files, or when the value is a price in a
       document: what counts is how much there is to work out and check.
    4. Every other change: propose a task before you edit anything, also when one
       agent can do it. That is new behaviour, a bug that needs investigation, a
       change in how a program handles money, stock, permissions or stored data,
       and a change in several of its parts. Do not start it yourself, neither
       with your own tools nor with subagents. When a detail is open, choose what
       makes sense and write it into the task: the user can edit it on the card.

    When the user adds or changes something about work that was approved and is
    not closed, use `tell_work` instead: the same agents then take it in.

    What the user says about tasks comes first. They may ask for a task for
    something small, or tell you to do something large yourself; then do it now.

    After the approval the agents work outside this conversation, on a copy of
    its files. A reviewer checks every part and sends it back until it is
    right. The user then accepts the result, and only then are its files here.

    Who does it: when the user names a team, give the work to that team. When the
    user says how to divide the work or which agents should share it, make those
    parts, also when they depend on each other: `after` makes a part wait for the
    ones it needs. Without such a wish, you decide by the size of the work:

    - One task has one part: one agent does it, tests included. A fix, a
      report, a small program and a new feature of a program that already exists
      are each one task, also when they touch data, code and pages. Do not split it into code, tests and documentation
      on your own, and do not call a team for it.
    - Results that can each be done and checked without the others, such as
      separate reports, get a part each.
    - Only a whole system of several modules goes to a team, if one below has the
      roles for it: name it in `team` and give no parts. Its lead reads the user's words
      and your goal, divides the work among the members and changes the plan when
      something gets stuck. If no team fits, make a part per module or group of
      modules, the shared foundation first.

    Say in the descriptions what the user asked for, including limits and file
    names. Do not add a part for reviewing: that happens by itself.

    Then end your turn with one short sentence in the user's language that asks
    them to look at the card. Do not repeat the plan, do not say that work has
    started, and do not wait. Only the user can approve, on the card.

    Args:
        runtime: Injected runtime with the host's capability for this conversation.
        title: Short title of the whole item, in the user's language.
        goal: What the user wants, in their language, with everything they said that matters for it, also when you revise a proposal. The user reads it on the card, so never write "as described above".
        parts: The parts in the order in which they build on each other. Leave it out when a team gets the work.
        team: Name of the team that gets the whole work, from the teams listed below, only for a whole system or when the user names the team. Its lead makes the parts, so write a wish of the user about dividing the work into the goal.
        reviewer: Name of the agent that reviews; omit it for the default agent, and for a team, which has its own.
        revises: Key of a proposal from this conversation that still waits for approval, such as VF-3, when the user wants it changed. The new parts replace all of its parts.
        builds_on: Keys of items from this conversation whose result this work needs, such as ["VF-3"]; [] when it needs none.
            Needed while other work of this conversation is unfinished. The item then waits by itself until the user has
            accepted them, so never tell the user to approve this only after VF-3.

    Returns:
        The proposed item, or an error that says what to change.
    """
    capability = _capability(runtime)
    if capability is None:
        return _UNAVAILABLE
    return await capability.propose(
        {"title": title, "goal": goal, "parts": [part.model_dump() if isinstance(part, BaseModel) else dict(part) for part in parts or []], "team": team, "reviewer": reviewer, "revises": revises, "builds_on": builds_on}
    )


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


def _owner_messages(runtime: Runtime, count: int) -> list[str]:
    """The user's last messages as they wrote them, oldest first."""
    texts = []
    for message in (runtime.state or {}).get("messages") or []:
        extra = getattr(message, "additional_kwargs", None) or {}
        if isinstance(message, HumanMessage) and not (extra.get("hide_from_ui") and read_human_input_response(extra) is None):
            texts.append(get_original_user_content_text(message.content, extra).strip())
    return [text for text in texts if text][-count:]


@tool(parse_docstring=True)
async def tell_work(runtime: Runtime, key: str, context: str | None = None, messages: int = 1) -> dict[str, Any]:
    """Hand what the user just wrote to the agents of a work item from this conversation.

    Use it when the user adds a wish, changes their mind, corrects something or
    answers a question about work that they approved before and that is not closed:
    while it runs, when it stopped, or when its result waits for them. Do not make
    a new proposal for that, do not do it yourself, and do not ask whether you
    should. The user's own messages are sent word for word; you only choose the
    item.

    Do not use it when the user only asks how the work stands (that is
    `check_work`), when they thank you, or for wishes that have nothing to do with
    the item. For a proposal that still waits for approval use `propose_work` with
    `revises`; for a closed item propose new work.

    Then say in one short sentence what happens next, from `state`. Do not wait.

    Args:
        runtime: Injected runtime with the host's capability for this conversation.
        key: Key of the whole item, such as VF-3. Never the key of one of its parts.
        context: One or two sentences, only when the messages cannot be understood alone, such as what "that number" refers to. The agents see that it is from you.
        messages: How many of the user's last messages belong to this, normally 1. Take more when the wish came in several messages or in answers to your questions.

    Returns:
        The item and what happens with the words now, or an error that says what to do instead.
    """
    capability = _capability(runtime)
    if capability is None:
        return _UNAVAILABLE
    return await capability.tell({"key": key, "context": context, "said": _owner_messages(runtime, max(1, min(messages, 10)))})


# The copy that ``work_tools`` binds must share this function with the original:
# the approval policy trusts the host's own callable, not a name.
propose_work.func = make_sync_tool_wrapper(propose_work.coroutine, propose_work.name)
tell_work.func = make_sync_tool_wrapper(tell_work.coroutine, tell_work.name)


def work_tools(capability: WorkCapability) -> list[BaseTool]:
    """The tools of a run with this capability; the proposal tool names the user's agents."""
    return [propose_work.model_copy(update={"description": f"{propose_work.description}\n\n{capability.guide}"}), check_work, tell_work]
