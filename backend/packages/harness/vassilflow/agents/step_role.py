"""The tools a host-started step does without.

A host service such as the work board runs an agent for one step on a private
copy of the files, and reads the result from the files and the final reply. No
chat shows that run, so tools that present files or inspect the chat have no
use there, yet every model call pays for their schemas. A step that only reads
(a lead that plans, a reviewer) also goes without the tools that write or ask.

This only removes tools. What remains still passes the agent's own policy,
authorization and approval.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any, Final

from langchain.tools import BaseTool

from vassilflow.agents.interaction_policy import ASK_CLARIFICATION_TOOL_NAME
from vassilflow.runtime.context_keys import STEP_ROLE_CONTEXT_KEY

WORK_STEP: Final = "work"
READ_STEP: Final = "read"
# A harness-search session has one mission over files that the host laid out. It
# needs none of the chat's instructions, skills or memory, so it gets the file
# tools and a short prompt of its own (``SESSION_PROMPT`` in the lead prompt).
EDIT_STEP: Final = "edit"
INSPECT_STEP: Final = "inspect"
SESSION_STEPS: Final[frozenset[str]] = frozenset({EDIT_STEP, INSPECT_STEP})
STEP_ROLES: Final[frozenset[str]] = frozenset({WORK_STEP, READ_STEP}) | SESSION_STEPS

_CHAT_TOOLS: Final[frozenset[str]] = frozenset({"present_files", "present_shared_artifact", "list_uploaded_files", "inspect_run_status", "review_skill_package"})
_WRITE_TOOLS: Final[frozenset[str]] = frozenset({"write_file", "str_replace", "delete_file", "image_search", ASK_CLARIFICATION_TOOL_NAME})
_INSPECT_TOOLS: Final[frozenset[str]] = frozenset({"ls", "read_file", "glob", "grep"})
_SESSION_TOOLS: Final[dict[str, frozenset[str]]] = {INSPECT_STEP: _INSPECT_TOOLS, EDIT_STEP: _INSPECT_TOOLS | {"write_file", "str_replace"}}


def step_role(context: object) -> str | None:
    """The role the Gateway pinned for this run, or None for a chat."""
    value = context.get(STEP_ROLE_CONTEXT_KEY) if isinstance(context, Mapping) else None
    return value if value in STEP_ROLES else None


def tools_for_step(tools: Iterable[BaseTool | Any], role: str | None) -> list[BaseTool | Any]:
    if role in SESSION_STEPS:
        return [tool for tool in tools if getattr(tool, "name", None) in _SESSION_TOOLS[role]]
    dropped = _CHAT_TOOLS | _WRITE_TOOLS if role == READ_STEP else _CHAT_TOOLS if role == WORK_STEP else frozenset()
    return [tool for tool in tools if getattr(tool, "name", None) not in dropped]
