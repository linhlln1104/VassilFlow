"""Render a thread's messages as a plain-text trajectory for the proposer.

Every event stays present, and the text as a whole is never shortened: it is a
file that the proposer reads in parts. Only a single observation above
``OBS_TRUNC`` is cut, with an explicit marker. The reference method refuses a
limit below 10,000 characters, because a proposer that sees cut observations
diagnoses defects that the solver never had.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from typing import Any

OBS_TRUNC = 50_000
TRUNCATED = "[... cut by the renderer, not by the agent ...]"
_ROLE = {"human": "user", "user": "user", "ai": "assistant", "assistant": "assistant", "tool": "tool", "system": "system"}


def _text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, Sequence):
        parts = []
        for block in content:
            if isinstance(block, str):
                parts.append(block)
            elif isinstance(block, Mapping) and block.get("type") == "text" and isinstance(block.get("text"), str):
                parts.append(block["text"])
        return "\n".join(parts)
    return ""


def _cut(text: str, limit: int) -> str:
    text = text.strip()
    if len(text) <= limit:
        return text
    head = limit * 2 // 3
    return f"{text[:head]}\n{TRUNCATED}\n{text[-(limit - head) :]}"


def _events(messages: Sequence[Mapping[str, Any]], obs_trunc: int) -> list[str]:
    out: list[str] = []
    for index, message in enumerate(messages, 1):
        if not isinstance(message, Mapping):
            continue
        role = _ROLE.get(str(message.get("type") or message.get("role") or ""), "other")
        if role == "system":
            continue
        name = message.get("name") if role == "tool" else None
        lines = [f"## {index} · {role}" + (f" {name}" if name else "")]
        body = _text(message.get("content"))
        if body.strip():
            lines.append(_cut(body, obs_trunc))
        for call in message.get("tool_calls") or []:
            if isinstance(call, Mapping):
                args = json.dumps(call.get("args"), ensure_ascii=False, sort_keys=True)
                lines.append(f"-> {call.get('name')} {_cut(args, obs_trunc)}")
        out.append("\n".join(lines))
    return out


def render(messages: Sequence[Mapping[str, Any]], *, obs_trunc: int = OBS_TRUNC) -> str:
    """Return the whole trajectory as text."""
    return "\n\n".join(_events(messages, obs_trunc))
