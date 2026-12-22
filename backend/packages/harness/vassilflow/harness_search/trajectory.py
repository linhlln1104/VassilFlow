"""Render a thread's messages as a plain-text trajectory for the proposer.

Every event stays present: the reference method relies on the proposer seeing
the whole sequence, so long observations are cut with an explicit marker
rather than dropping whole events. When the text would exceed ``max_chars`` the
observation limit shrinks until it fits.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from typing import Any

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


def _events(messages: Sequence[Mapping[str, Any]], obs_trunc: int, args_trunc: int) -> list[str]:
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
            lines.append(_cut(body, obs_trunc if role == "tool" else max(obs_trunc, 4000)))
        for call in message.get("tool_calls") or []:
            if isinstance(call, Mapping):
                args = json.dumps(call.get("args"), ensure_ascii=False, sort_keys=True)
                lines.append(f"-> {call.get('name')} {_cut(args, args_trunc)}")
        out.append("\n".join(lines))
    return out


def render(messages: Sequence[Mapping[str, Any]], *, max_chars: int = 200_000, obs_trunc: int = 1500, args_trunc: int = 600) -> str:
    """Return the trajectory text, shrinking observations until it fits ``max_chars``."""
    while True:
        text = "\n\n".join(_events(messages, obs_trunc, args_trunc))
        if len(text) <= max_chars or obs_trunc <= 120:
            return text if len(text) <= max_chars else text[:max_chars] + f"\n{TRUNCATED}"
        obs_trunc = max(120, obs_trunc // 2)
        args_trunc = max(120, args_trunc // 2)


def counts(messages: Sequence[Mapping[str, Any]]) -> dict[str, int]:
    """Model turns and tool calls by name, for the experiment record."""
    model_turns = 0
    tools: dict[str, int] = {}
    for message in messages:
        if not isinstance(message, Mapping):
            continue
        if _ROLE.get(str(message.get("type") or message.get("role") or "")) == "assistant":
            model_turns += 1
            for call in message.get("tool_calls") or []:
                if isinstance(call, Mapping) and isinstance(call.get("name"), str):
                    tools[call["name"]] = tools.get(call["name"], 0) + 1
    return {"model_turns": model_turns, **{f"tool:{name}": n for name, n in sorted(tools.items())}}
