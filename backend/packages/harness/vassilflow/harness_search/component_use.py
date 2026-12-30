"""Whether a run really used the parts of its harness.

Advertising a skill proves nothing. This reads the run's messages and says, for
each part, whether the agent asked for it, whether the tool answered, and
whether the answer held this version of the text. The messages come from the
event log, so a read that context compaction removed later still counts.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Mapping, Sequence
from typing import Any

from vassilflow.harness_search import overlay, surface

_READ_TOOLS = frozenset({"read_file"})
_LINE_NUMBER = re.compile(r"^\s*\d+(?:\t|\s*[|:→])\s?", re.MULTILINE)


def _text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, Sequence):
        return "\n".join(str(block.get("text") or "") for block in content if isinstance(block, Mapping))
    return ""


def _calls(messages: Sequence[Mapping[str, Any]]) -> list[tuple[str, Mapping[str, Any], Mapping[str, Any] | None]]:
    """Each tool call with its result. A call id counts only until the next message that calls it again."""
    out: list[tuple[str, Mapping[str, Any], Mapping[str, Any] | None]] = []
    open_calls: dict[str, int] = {}
    for message in messages:
        kind = message.get("type") or message.get("role")
        if kind in ("ai", "assistant"):
            for call in message.get("tool_calls") or []:
                if isinstance(call, Mapping):
                    open_calls[str(call.get("id"))] = len(out)
                    args = call.get("args")
                    out.append((str(call.get("name")), args if isinstance(args, Mapping) else {}, None))
        elif kind == "tool" and (index := open_calls.pop(str(message.get("tool_call_id")), None)) is not None:
            out[index] = (*out[index][:2], message)
    return out


def _has_text(result: Mapping[str, Any], text: str) -> bool:
    """Whether the result holds every line of ``text``, with or without line numbers."""
    shown = _LINE_NUMBER.sub("", _text(result.get("content")))
    lines = {line.strip() for line in shown.splitlines()} | {line.strip() for line in _text(result.get("content")).splitlines()}
    return all(line.strip() in lines for line in text.splitlines() if line.strip())


def _answered(result: Mapping[str, Any] | None) -> bool:
    return result is not None and result.get("status") != "error" and not _text(result.get("content")).lstrip().startswith("Error")


def track(tree: surface.Tree, messages: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """One row per skill, script and helper agent: ``state`` is ``used``, ``partly_read``, ``failed`` or ``not_used``."""
    calls = _calls(messages)
    rows: list[dict[str, Any]] = []

    def add(kind: str, name: str, text: str, tries: list[tuple[Mapping[str, Any] | None, bool]], **more: Any) -> None:
        good = [whole for result, whole in tries if _answered(result)]
        state = "used" if any(good) else "partly_read" if good else "failed" if tries else "not_used"
        rows.append({"kind": kind, "name": name, "version": hashlib.sha256(text.encode()).hexdigest()[:12], "state": state, "requests": len(tries), "answers": len(good), **more})

    for name in surface.skill_names(tree):
        path, text = overlay.skill_virtual_path(name), tree[surface.skill_path(name)]
        reads = [(str(args.get("path")), result) for tool, args, result in calls if tool in _READ_TOOLS]
        # The same skill asked for elsewhere, for example among the deployment's public skills.
        astray = sorted({asked for asked, _ in reads if asked != path and asked.replace("\\", "/").endswith(f"/{name}/SKILL.md")})
        add("skill", name, text, [(result, result is not None and _has_text(result, text)) for asked, result in reads if asked == path], wrong_paths=astray)
    for rel in surface.script_names(tree):
        path = overlay.script_virtual_path(rel)
        add("script", rel, tree[rel], [(result, True) for tool, args, result in calls if tool == "run_python" and args.get("path") == path])
    for name in surface.agent_names(tree):
        add("agent", name, tree[surface.agent_path(name)], [(result, True) for tool, args, result in calls if tool == "task" and args.get("subagent_type") == name])
    return rows
