"""What a harness may do inside the tool loop: pick from actions that the host owns.

The reference method lets a harness carry plugins or shell hooks. Here
``hooks.json`` is data. It can remind the agent after a tool call and hold back
the end of the run once or twice until a file exists or a script of the harness
passes. It cannot refuse a call, change its arguments, add a tool or run
anything outside the offline container.
"""

from __future__ import annotations

import fnmatch
import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from vassilflow.config.paths import VIRTUAL_PATH_PREFIX

MAX_BYTES = 8_000
MAX_RULES = 6
MAX_TEXT = 400
# How often one reminder may appear, and how often the end may be held back.
MAX_REMINDERS = 3
MAX_HOLDS = 2
WATCHED_TOOLS = frozenset({"write_file", "str_replace", "read_file", "ls", "glob", "grep", "run_python", "run_project_tests", "task"})
_FILE = re.compile(r"(?:workspace|outputs)/[^\s\\:*?\"<>|]+")


class HookError(ValueError):
    """``hooks.json`` asks for something the host does not offer."""


@dataclass(frozen=True)
class AfterTool:
    tool: str
    remind: str
    path: str = "*"
    failed: bool | None = None

    def matches(self, name: str, arguments: Mapping[str, Any], *, failed: bool) -> bool:
        if name != self.tool or (self.failed is not None and self.failed != failed):
            return False
        path = str(arguments.get("path") or arguments.get("script") or "").removeprefix(f"{VIRTUAL_PATH_PREFIX}/")
        return self.path == "*" or fnmatch.fnmatchcase(path, self.path)


@dataclass(frozen=True)
class BeforeFinish:
    remind: str
    file: str = ""
    script: str = ""
    args: tuple[str, ...] = ()


@dataclass(frozen=True)
class Hooks:
    after_tool: tuple[AfterTool, ...] = ()
    before_finish: tuple[BeforeFinish, ...] = ()


def _text(rule: Mapping[str, Any]) -> str:
    text = rule.get("remind")
    if not isinstance(text, str) or not text.strip() or len(text) > MAX_TEXT:
        raise HookError(f"every rule needs `remind`, a text of at most {MAX_TEXT} characters")
    return text.strip()


def _rules(data: Mapping[str, Any], key: str, allowed: set[str]) -> list[Mapping[str, Any]]:
    rules = data.get(key, [])
    if not isinstance(rules, list) or len(rules) > MAX_RULES or not all(isinstance(rule, Mapping) for rule in rules):
        raise HookError(f"`{key}` must be a list of at most {MAX_RULES} rules")
    for rule in rules:
        if unknown := sorted(set(rule) - allowed):
            raise HookError(f"`{key}` has no {', '.join(map(str, unknown))}; it takes {', '.join(sorted(allowed))}")
    return rules


def parse(text: str) -> Hooks:
    """Read ``hooks.json``; anything that is not one of the host's actions raises ``HookError``."""
    if len(text) > MAX_BYTES:
        raise HookError(f"over the cap of {MAX_BYTES} characters")
    try:
        data = json.loads(text)
    except (ValueError, RecursionError) as exc:
        raise HookError(f"not JSON: {exc}") from exc
    if not isinstance(data, Mapping) or set(data) - {"after_tool", "before_finish"}:
        raise HookError("the top level takes only `after_tool` and `before_finish`")
    after = []
    for rule in _rules(data, "after_tool", {"tool", "path", "failed", "remind"}):
        if rule.get("tool") not in WATCHED_TOOLS:
            raise HookError(f"`tool` must be one of {', '.join(sorted(WATCHED_TOOLS))}")
        path, failed = rule.get("path", "*"), rule.get("failed")
        if not isinstance(path, str) or len(path) > 200 or not (failed is None or isinstance(failed, bool)):
            raise HookError("`path` is a pattern such as outputs/*.csv and `failed` is true or false")
        after.append(AfterTool(tool=rule["tool"], remind=_text(rule), path=path.removeprefix(f"{VIRTUAL_PATH_PREFIX}/"), failed=failed))
    before = []
    for rule in _rules(data, "before_finish", {"file", "script", "args", "remind"}):
        file, script, args = rule.get("file", ""), rule.get("script", ""), rule.get("args", [])
        if bool(file) == bool(script) or not isinstance(file, str) or not isinstance(script, str):
            raise HookError("a `before_finish` rule names either a `file` that must exist or a `script` that must pass")
        file = file.removeprefix(f"{VIRTUAL_PATH_PREFIX}/")
        if file and (not _FILE.fullmatch(file) or ".." in file.split("/")):
            raise HookError(f"{file!r} is not a file below workspace/ or outputs/")
        if not isinstance(args, list) or len(args) > 10 or not all(isinstance(arg, str) and len(arg) <= 300 for arg in args):
            raise HookError("`args` is a list of at most 10 texts")
        before.append(BeforeFinish(remind=_text(rule), file=file, script=script, args=tuple(args)))
    return Hooks(after_tool=tuple(after), before_finish=tuple(before))
