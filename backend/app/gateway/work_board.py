"""The work board service: agents work on items, a reviewer agent checks them.

An item assigned to a custom agent gets a home thread bound to that agent. Its
files are the item's workspace: a copy of the source thread's files when the
item names one, empty otherwise. Starting the item runs the agent there. When
the run ends, a reviewer agent reads a copy of the result with the host's own
checks and a diff since the start, and names its points. Points that matter go
back to the worker as a new run on the same thread, for as long as they get
solved (``app.gateway.work_review``); then the item is blocked for the user.

An item assigned to a team first runs the team lead, which splits it into
subtasks for the members. The subtasks run one after another, or up to
``work_board.max_parallel_subtasks`` at a time when the lead says they do not
depend on each other. Each starts from a copy of the parent's files, and once
approved its changes are merged back, so a later subtask builds on the result.
A file that another subtask changed in the meantime is never overwritten: the
worker gets both versions, puts its change back and is reviewed again. Subtasks
merged onto each other's work get one more review of the whole. When a subtask
fails its review, its checks or its budget, the lead plans the rest again, at most
``work_board.max_replans`` times per start; any other block waits for the user.
A subtask that stopped keeps its files, its thread and its history: the lead
changes what it has to do, puts a new subtask before it, or drops it with a reason.
The owner's own words reach every worker, reviewer and lead in full, and stand
above what the lead wrote. The owner can also take a stopped subtask as it is.
The lead can also ask the user instead of planning; the next start then goes
back to the lead first.

An agent in a conversation can propose an item, with or without its subtasks
(``app.gateway.work_proposals``); nothing runs before the owner approves it. The
subtasks of a proposal run like a team's, with the item's own agent as the lead.
A finished item waits for the owner, who accepts it, sends it back with notes or
drops it. Accepting copies the changed files into the conversation that the item
came from. An item can do without that step; then its result goes there at once.

Every step is an ordinary run of the owner, with the owner's permissions and
the deployment's model policy. Steps run in this process; after a restart the
next board read marks interrupted items blocked, and the user restarts them.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import shutil
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager, nullcontext
from pathlib import Path
from typing import Any

from langchain_core.messages import HumanMessage
from vassilflow_extension_api.agent_runs import AgentRunError

from app.gateway import conversation_delivery
from app.gateway.conversation_delivery import ResultUnavailableError
from app.gateway.extension_agent_runs import start_when_free
from app.gateway.project_model_policy import thread_policy_projects
from app.gateway.work_review import (
    ELSEWHERE,
    MAX_NOTES,
    REVIEWS,
    blocking,
    count_tries,
    finished,
    parse_review,
    points_text,
    remarks,
    review_rules,
    review_text,
    rounds_used,
    small,
    solved,
    standing,
)
from vassilflow.agents.human_input import extract_unanswered_human_input_request, read_human_input_response
from vassilflow.agents.step_role import READ_STEP, WORK_STEP
from vassilflow.approvals.middleware import UNATTENDED_REFUSAL
from vassilflow.approvals.policy import refused_unattended
from vassilflow.config.app_config import get_app_config
from vassilflow.config.paths import get_paths
from vassilflow.harness_search import evidence
from vassilflow.harness_search.selection import RunView
from vassilflow.persistence.thread_meta import THREAD_BOARD_ROLE_METADATA_KEY
from vassilflow.runtime import ConflictError
from vassilflow.runtime.runs.verification import is_budget_stop
from vassilflow.sandbox.project_tools import host_can_test_project
from vassilflow.sandbox.security import is_host_bash_allowed
from vassilflow.utils.file_io import await_drained

logger = logging.getLogger(__name__)

THREAD_ROLE_KEY = THREAD_BOARD_ROLE_METADATA_KEY
THREAD_ITEM_KEY = "work_board_item"
# The built-in agent. It always exists, and no custom agent can have this name.
DEFAULT_AGENT = "lead_agent"
# What a blocked item waits for, besides "user" and "subtask".
APPROVAL, ACCEPTANCE = "approval", "acceptance"
_TERMINAL = ("success", "error", "timeout", "interrupted", "waiting_for_input")
_REVIEW_BRIEF = "workspace/.review/brief.md"
_SUBTASKS = re.compile(r"```subtasks\s*\n(.*?)```", re.DOTALL | re.IGNORECASE)
_NEEDS_USER = re.compile(r"```needs_user\s*\n(.*?)```", re.DOTALL | re.IGNORECASE)
_MERGE_UPLOADS = "uploads/merge"
_WORK_HEADING = "# Work item"
# Paths a prompt lists, so that an agent can open files without searching first.
_MAX_LISTED_FILES = 80
_MAX_LISTED_EXTRAS = 20
# Characters of the owner's later words in one prompt; the newest stay.
_MAX_OWNER_CHARS = 24_000
# Times one subtask may put its change back after a merge conflict.
_MAX_MERGE_CONFLICTS = 2


class BoardError(Exception):
    """A request the board refuses; ``status_code`` maps to the HTTP answer."""

    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


def item_key(item: Mapping[str, Any]) -> str:
    return f"VF-{item['number']}"


def _user_message(text: str) -> dict[str, Any]:
    return {"messages": [{"role": "user", "content": text}]}


def _text(message: Mapping[str, Any]) -> str:
    content = message.get("content")
    if isinstance(content, list):
        content = "\n".join(block.get("text", "") for block in content if isinstance(block, Mapping) and block.get("type") == "text")
    return content if isinstance(content, str) and content.strip() else ""


def final_text(messages: list[dict[str, Any]]) -> str:
    return next((text for m in reversed(messages) if m.get("type") in ("ai", "assistant") and (text := _text(m))), "")


def owner_words(messages: list[dict[str, Any]]) -> list[str]:
    """What the user wrote in a worker's thread, next to the board's own prompts and the host's hidden notes."""
    said = []
    for message in messages:
        extra = message.get("additional_kwargs") or {}
        if message.get("type") != "human" or (extra.get("hide_from_ui") and read_human_input_response(extra) is None):
            continue
        text = _text(message).strip()
        if text and not text.startswith(_WORK_HEADING):
            said.append(text[:4000])
    return said[-10:]


def _subtasks_block(text: str) -> list[Mapping[str, Any]]:
    match = _SUBTASKS.findall(text or "")
    if not match:
        raise ValueError("no ```subtasks block")
    try:
        data = json.loads(match[-1])
    except json.JSONDecodeError as exc:
        raise ValueError(f"the subtasks block is not JSON: {exc}") from exc
    if not isinstance(data, list) or not data:
        raise ValueError("the subtasks block must be a non-empty JSON list")
    for index, entry in enumerate(data, 1):
        if not isinstance(entry, Mapping):
            raise ValueError(f"subtask {index} is not an object")
    return data


def _check_member(index: int, assignee: str, members: set[str]) -> str:
    if assignee not in members:
        raise ValueError(f"subtask {index} is assigned to {assignee or 'nobody'}; choose one of: {', '.join(sorted(members))}")
    return assignee


def _subtask_fields(entry: Mapping[str, Any]) -> dict[str, str]:
    """What an entry of a plan says; empty where it says nothing."""
    values = {name: str(entry.get(name) or "").strip() for name in ("title", "description", "assignee")}
    return {"title": values["title"][:300], "description": values["description"][:8000], "assignee": values["assignee"].lower()}


def _new_subtask(index: int, entry: Mapping[str, Any], members: set[str]) -> dict[str, Any]:
    fields = _subtask_fields(entry)
    if not fields["title"]:
        raise ValueError(f"subtask {index} has no title")
    _check_member(index, fields["assignee"], members)
    return fields


def parse_subtasks(text: str, members: set[str], limit: int, *, parallel: bool = False) -> list[dict[str, Any]]:
    """The lead's plan; raises ValueError with the reason a retry should fix.

    With ``parallel`` a subtask can carry ``after``, the numbers of the earlier
    subtasks it waits for. One without it waits for all of them.
    """
    data = _subtasks_block(text)
    if len(data) > limit:
        raise ValueError(f"at most {limit} subtasks are allowed, got {len(data)}")
    plan: list[dict[str, Any]] = []
    for index, entry in enumerate(data, 1):
        plan.append(_new_subtask(index, entry, members))
        after = entry.get("after") if parallel else None
        if after is not None:
            if not isinstance(after, list) or any(type(n) is not int or not 1 <= n < index for n in after):
                raise ValueError(f"subtask {index}: `after` must be a list with the numbers of earlier subtasks")
            plan[-1]["after"] = sorted(set(after))
    return plan


def parse_replan(text: str, members: set[str], limit: int, unfinished: Sequence[Mapping[str, Any]], *, parallel: bool = False) -> tuple[list[dict[str, Any]], dict[str, str]]:
    """The lead's new plan: everything still to do in its order, and why the dropped subtasks go, by ID.

    An entry with the ``key`` of an unfinished subtask keeps it with its files
    and can change it; with ``drop`` it is given up. An entry without is a new
    subtask. Unfinished subtasks that the lead does not name stay, after the
    others, except stopped ones: about these the lead has to decide.
    Each entry of the order holds ``id`` (None for a new one), the changed
    ``fields``, and ``after``: the 1-based numbers of the entries it waits for,
    or None for all before it, as always without ``parallel``. Raises ValueError
    like ``parse_subtasks``.
    """
    known = {item_key(part): part for part in unfinished}
    order: list[dict[str, Any]] = []
    asked_after: list[tuple[int, Any]] = []
    dropped: dict[str, str] = {}
    numbers: dict[int | str, int] = {}
    listed: set[str] = set()
    for index, entry in enumerate(_subtasks_block(text), 1):
        key = str(entry.get("key") or "").strip().upper()
        if key:
            if key not in known:
                raise ValueError(f"{key} is not an unfinished subtask; these are: {', '.join(known)}. Leave `key` out for a new one")
            if key in listed:
                raise ValueError(f"{key} is listed twice")
            listed.add(key)
            if "drop" in entry:
                reason = entry["drop"].strip() if isinstance(entry["drop"], str) else ""
                if not reason:
                    raise ValueError(f"say in `drop` why {key} is given up")
                dropped[known[key]["id"]] = reason[:1000]
                continue
            fields = {name: value for name, value in _subtask_fields(entry).items() if value and value != known[key].get(name)}
            if "assignee" in fields:
                _check_member(index, fields["assignee"], members)
            order.append({"id": known[key]["id"], "fields": fields})
        else:
            order.append({"id": None, "fields": _new_subtask(index, entry, members)})
        numbers[index] = len(order)
        if key:
            numbers[key] = len(order)
        asked_after.append((index, entry.get("after") if parallel else None))
    if undecided := [key for key, part in known.items() if part["status"] == "blocked" and key not in listed]:
        raise ValueError(f"say what happens to {', '.join(undecided)}: list it with its `key` to keep it and its files, or with `drop` and the reason")
    if (added := sum(entry["id"] is None for entry in order)) > limit:
        raise ValueError(f"at most {limit} new subtasks are allowed, got {added}")
    for key, part in known.items():
        if key not in listed:
            order.append({"id": part["id"], "fields": {}})
            numbers[key] = len(order)
    by_id = {entry["id"]: number for number, entry in enumerate(order, 1) if entry["id"]}
    waited = {part["id"]: part.get("depends_on") for part in unfinished}
    places = [part["id"] for part in unfinished]
    new = {number for number, entry in enumerate(order, 1) if entry["id"] is None}

    def kept_after(entry: Mapping[str, Any]) -> set[int] | None:
        """What a kept subtask waited for; the new subtasks, and what a dropped one waited for itself, take its place."""
        if not parallel or waited[entry["id"]] is None:
            return None
        found, seen, look = set(), set(), list(waited[entry["id"]])
        while look:
            other = look.pop()
            if other in by_id:
                found.add(by_id[other])
            elif other in dropped and other not in seen:
                seen.add(other)
                found |= new
                look += places[: places.index(other)] if waited[other] is None else waited[other]
        return found

    for number, entry in enumerate(order, 1):
        index, after = asked_after[number - 1] if number <= len(asked_after) else (0, None)
        if after is not None:
            if not isinstance(after, list):
                raise ValueError(f"subtask {index}: `after` must be a list")
            waits = set()
            for ref in after:
                name = ref.strip().upper() if isinstance(ref, str) else ref
                if type(name) not in (int, str) or name not in numbers or (type(name) is int and name >= index):
                    raise ValueError(f"subtask {index}: `after` names {ref!r}, which is no earlier number in this list and no unfinished subtask that stays")
                waits.add(numbers[name])
        else:
            waits = kept_after(entry) if entry["id"] else None
            if waits is not None and index:
                waits |= set(range(1, number))
        entry["after"] = None if waits is None else sorted(waits)
    _check_order(order, {number: key for key, number in numbers.items() if isinstance(key, str)})
    return order, dropped


def _check_order(order: Sequence[Mapping[str, Any]], keys: Mapping[int, str]) -> None:
    """Raises ValueError when subtasks wait for each other, which would leave them open for ever."""
    waits = {number: set(range(1, number) if entry["after"] is None else entry["after"]) for number, entry in enumerate(order, 1)}
    while ready := [number for number, before in waits.items() if not before & waits.keys()]:
        for number in ready:
            del waits[number]
    if waits:
        names = ", ".join(keys.get(number) or f'"{order[number - 1]["fields"]["title"]}"' for number in waits)
        raise ValueError(f"these subtasks wait for each other: {names}. Give each its own `after`")


def _plan_form(parallel: int, *, keep: str | None = None) -> list[str]:
    example = '{"title": "...", "description": "...", "assignee": "member-name"' + (', "after": []}' if parallel > 1 else "}")
    if keep:
        example += f', {{"key": "{keep}", "description": "..."' + (', "after": [1]}' if parallel > 1 else "}")
    return ["```subtasks", f"[{example}]", "```", "Write titles and descriptions in the language of the work item."]


def owner_said(item: Mapping[str, Any], subtasks: Sequence[Mapping[str, Any]] = ()) -> list[dict[str, str]]:
    """What the owner said about an item and its subtasks after it was written, oldest first.

    That is notes, answers, also those written in a worker's thread, and
    subtasks taken as they are. An answer comes with the question. Words from a
    thread count from the stop they answer: they are read only after the next
    run, and a note that started this run was said later.
    """
    said: list[dict[str, str]] = []
    for source in (item, *subtasks):
        about, question, heard, stopped_at = "" if source is item else item_key(source), "", set(), None
        for entry in source.get("history") or []:
            kind, texts, at = entry.get("kind"), [], entry.get("at")
            if kind == "needs_user":
                question = entry.get("question") or ""
            elif kind in ("blocked", "interrupted", "stopped"):
                question, stopped_at = (entry.get("stop") or {}).get("question") or question, at
            elif kind == "feedback":
                texts = [entry.get("notes")]
            elif kind == "work":
                texts = [text for text in entry.get("told") or [] if text not in heard]
                heard.update(texts)
                at, stopped_at = stopped_at or at, None
            elif kind == "taken":
                still = points_text(entry.get("points") or [])
                texts = [f"I take {about} as it is." + (f" These points are settled; do not raise them again:\n{still}" if still else "")]
            for text in filter(None, texts):
                said.append({"at": str(at or ""), "about": about, "question": question, "text": text})
                question = ""
            if kind in ("work", "taken", "planned", "replanned"):
                question = ""
    return sorted(said, key=lambda word: word["at"])


def owner_section(item: Mapping[str, Any], said: Sequence[Mapping[str, str]]) -> list[str]:
    """The owner's request in their own words, for every agent of the item."""
    kept, size = [], 0
    for word in reversed(said):
        size += len(word["text"])
        if kept and size > _MAX_OWNER_CHARS:
            break
        kept.insert(0, word)
    lines = [f"## What the owner asked for: {item['title']}", item.get("description") or "(no description)", ""]
    if kept:
        lines += ["## What the owner said later", "Oldest first. Where two differ, the later one holds.", ""]
        lines += [f"({len(said) - len(kept)} older ones are left out here.)", ""] if len(kept) < len(said) else []
    for word in kept:
        where = f", about {word['about']}" if word["about"] else ""
        lines += [f"### {word['at'][:16].replace('T', ' ')}{where}", *([f"Asked: {word['question']}"] if word["question"] else []), word["text"], ""]
    return lines


def file_list(user_data: Path) -> list[str]:
    """The paths of the agent's files; what a section holds beyond its limit is left to ``ls``."""
    lines: list[str] = []
    for section, limit in (("uploads", _MAX_LISTED_EXTRAS), ("workspace", _MAX_LISTED_FILES), ("outputs", _MAX_LISTED_EXTRAS)):
        root = user_data / section
        paths = [path.relative_to(root).as_posix() for path in evidence.iter_files(root)]
        lines += [f"- /mnt/user-data/{section}/{rel}" for rel in paths[:limit]]
        if len(paths) > limit:
            lines.append(f"- and {len(paths) - limit} more in /mnt/user-data/{section}; use `ls` to see them")
    return lines


def refused_tools(messages: list[dict[str, Any]]) -> list[str]:
    """Tools an agent called in this thread that needed an approval nobody could give."""
    names = [m.get("name") for m in messages if m.get("type") == "tool" and m.get("status") == "error" and UNATTENDED_REFUSAL in str(m.get("content"))]
    return sorted({name for name in names if isinstance(name, str)})


_OWNER_FIRST = "The lead wrote what to do from the owner's request. Where the two differ, the owner's words hold; they also stand above the reviewer's. Say in your reply where you followed them against one of the others."


def _files_section(files: list[str] | None) -> list[str]:
    return ["## Your files", *files, "Open the ones you need together, in one turn.", ""] if files else []


def run_limits(*, shell: bool, tests: bool) -> str | None:
    """What the agents of an item cannot execute; None when they have a shell.

    Without it a lead plans "run the tests" and a reviewer sends good work back
    for a run that no agent can do.
    """
    if shell:
        return None
    if tests:
        return "No agent of this item has a shell. `run_project_tests` runs the Python tests; nothing else can be executed."
    return "No agent of this item can run code or tests: there is no shell and no test runner."


def _order_rules(limit: int, parallel: int, verb: str, limits: str | None = None, *, new: bool = False) -> list[str]:
    limited = [f"{limits} Do not plan a subtask that needs more than that, and do not make such a run part of what done means. The user runs it."] if limits else []
    many = f"{verb} at most {limit} {'new ' if new else ''}subtasks."
    if parallel <= 1:
        return [f"{many} They run one after another, in your order, each on the files the earlier ones left, and each is reviewed before the next starts.", *limited]
    waits = "In `after`, list the numbers of the earlier subtasks (the first is 1) whose result this one needs or whose files it also edits. `[]` means it can start at once."
    return [
        f"{many} Up to {parallel} of them run at the same time, each on its own copy of the files. Each is reviewed, then its changes are merged.",
        waits + (" The key of an unfinished subtask also works. Without `after` an entry waits for all entries before it." if new else ""),
        "Two subtasks that edit the same file must not run at the same time: order them with `after`, or make them one subtask. Do not split work only to run it in parallel.",
        *limited,
    ]


def worker_prompt(
    item: Mapping[str, Any],
    *,
    parent: Mapping[str, Any] | None,
    feedback: str | None,
    round_no: int,
    siblings: list[str] | None = None,
    files: list[str] | None = None,
    limits: str | None = None,
    asked: str | None = None,
    said: Sequence[Mapping[str, str]] = (),
) -> str:
    lines = [f"{_WORK_HEADING} {item_key(item)}: {item['title']}", ""]
    if parent is not None:
        lines += [f"This is one subtask of {item_key(parent)}: {parent['title']}.", "Earlier subtasks' results are already in your files. Do only this subtask.", ""]
        lines += owner_section(parent, said)
        if siblings:
            lines += ["## Open subtasks of other agents", *siblings, "Leave their part to them. A test that fails only because their part is missing is theirs too: name it in your reply.", ""]
    if item.get("description"):
        lines += ["## What to do", item["description"], ""]
    lines += [
        *([_OWNER_FIRST, ""] if parent is not None else []),
        *_files_section(files),
        "Your files are under /mnt/user-data/workspace and /mnt/user-data/outputs. Change project files where they are; the host takes over every change, so do not copy them to outputs.",
        *([f"{limits} Do not look for another way to run something: check your work by reading it, and say in your reply what was not run."] if limits else []),
        "When you finish, reply with what you changed, how you checked it, and what you could not verify.",
        "Reply in the language of the work item.",
    ]
    if feedback:
        heading = f"## Reviewer feedback, round {round_no}" if round_no else "## What changed since your last reply"
        lines += ["", heading, feedback]
    if asked:
        lines += ["", "## What the owner of the item asks for now", asked]
    if feedback or asked:
        lines += ["", "Address every point above, then reply again."]
    return "\n".join(lines)


def conflict_notes(conflicts: list[str], deleted: list[str]) -> str:
    return "\n".join(
        [
            "Other subtasks were merged while you worked, and they changed files you changed too:",
            *(f"- /mnt/user-data/{rel}" + (" (you deleted it)" if rel in deleted else "") for rel in conflicts),
            f"Your files now hold the merged result, with their version of these files. Your own version of each is under /mnt/user-data/{_MERGE_UPLOADS}/, at the same path.",
            "Put your change back into the current files without undoing theirs, and check that both work together.",
        ]
    )


def review_prompt(
    item: Mapping[str, Any],
    changed: list[str] | None = None,
    *,
    parent: Mapping[str, Any] | None = None,
    siblings: list[str] | None = None,
    limits: str | None = None,
    earlier: bool = False,
    said: Sequence[Mapping[str, str]] = (),
) -> str:
    changed = changed or []
    listed = [f"- /mnt/user-data/{rel}" for rel in changed[:_MAX_LISTED_FILES]] + ([f"- and {len(changed) - _MAX_LISTED_FILES} more, named in the brief"] if len(changed) > _MAX_LISTED_FILES else [])
    return "\n".join(
        [
            f"You review work item {item_key(item)}: {item['title']}.",
            *([f"It is one subtask of {item_key(parent)}: {parent['title']}. Judge this subtask only."] if parent else []),
            "",
            *(["## Open subtasks of other agents", *siblings, ""] if siblings else []),
            "The worker's files are copied under /mnt/user-data/workspace and /mnt/user-data/outputs. You cannot change them.",
            "Read /mnt/user-data/" + _REVIEW_BRIEF + ": the task, the worker's reply, the host's own checks, and every changed file with its diff since the item started.",
            "The diff of a new file is the whole file, unless the brief says that it was cut. Open a changed file when its diff does not show enough, and open it in the same turn as the brief when you expect to need it.",
            *(["The changed files that exist now:", *listed] if listed else []),
            "",
            *review_rules(subtask=parent is not None, siblings=bool(siblings), earlier=earlier, limits=limits),
            "",
            *owner_section(parent or item, said),
        ]
    ).rstrip()


def _roster(members: list[Mapping[str, str]]) -> list[str]:
    return [f"- `{m['agent']}`" + (f": {m['role']}" if m.get("role") else "") for m in members]


def lead_prompt(item: Mapping[str, Any], team: Mapping[str, Any], members: list[Mapping[str, str]], limit: int, parallel: int = 1, files: list[str] | None = None, *, limits: str | None = None, asked: str | None = None) -> str:
    return "\n".join(
        [
            f"You lead the team {team['name']}. Plan work item {item_key(item)}: {item['title']}.",
            "",
            item.get("description") or "",
            "",
            *(["## What the owner of the item adds", asked, ""] if asked else []),
            "Every member and every reviewer gets this request in full, next to the description that you write.",
            "",
            "Team members:",
            *_roster(members),
            "",
            *_files_section(files),
            "Your files are under /mnt/user-data/workspace and /mnt/user-data/outputs; read what you need to plan, but do not do the work yourself.",
            *_order_rules(limit, parallel, "Split the item into", limits),
            "Every subtask costs its own work run and its own review. Use as few as the item needs: one is right for a small item, unless the item asks for more.",
            "Give each subtask to the member whose role fits it, with a description that says what done means. Together the subtasks cover everything the request asks for.",
            "",
            "End your reply with the plan, exactly in this form:",
            *_plan_form(parallel),
        ]
    )


def integration_prompt(
    item: Mapping[str, Any],
    team: Mapping[str, Any],
    members: list[Mapping[str, str]],
    limit: int,
    parallel: int,
    *,
    notes: str | None,
    limits: str | None = None,
    asked: str | None = None,
    said: Sequence[Mapping[str, str]] = (),
) -> str:
    """Asks the lead for subtasks that fix what the review of the combined result found, or what the owner asks for."""
    return "\n".join(
        [
            f"You lead the team {team['name']}. Every subtask of work item {item_key(item)} is finished and merged into your files, but {'the owner of the item' if asked else 'the reviewer'} asks for changes in the combined result.",
            "",
            *owner_section(item, said),
            *(["## The reviewer's notes", notes, ""] if notes else []),
            *(["## What the owner of the item asks for", asked, ""] if asked else []),
            "Team members:",
            *_roster(members),
            "",
            "Plan the subtasks that fix these points. Read what you need to plan, but do not do the work yourself.",
            *_order_rules(limit, parallel, "Give", limits),
            "",
            "End your reply with the plan, exactly in this form:",
            *_plan_form(parallel),
        ]
    )


def _stopped_section(part: Mapping[str, Any]) -> list[str]:
    """What the lead has to know about a subtask that stopped."""
    work = _last(part, "work")
    files = work.get("changed") or []
    # A stop at a review names its points as the reason; one after a later run does not.
    still = points_text(standing(part.get("history"))) if _last(part, "work", "review") == work else ""
    return [
        f"## {item_key(part)} stopped: {part['title']} (`{part['assignee']}`)",
        part.get("description") or "(no description)",
        "",
        "### Why it stopped",
        part.get("blocked_reason") or "(no reason)",
        "",
        *(["### What the last review asked for before that", still, ""] if still else []),
        "### The worker's last reply",
        (work.get("reply") or "(no reply)")[:2000],
        "",
        f"### The files it has changed so far ({len(files)})",
        *([f"- {rel}" for rel in files[:_MAX_LISTED_FILES]] or ["(none)"]),
        "",
    ]


def replan_prompt(
    item: Mapping[str, Any],
    team: Mapping[str, Any],
    members: list[Mapping[str, str]],
    limit: int,
    parallel: int = 1,
    *,
    blocked: Mapping[str, Any],
    subtasks: list[Mapping[str, Any]],
    question: str | None = None,
    limits: str | None = None,
    asked: str | None = None,
    said: Sequence[Mapping[str, str]] = (),
) -> str:
    """Asks the lead what to change so that the unfinished subtasks can go on.

    ``question`` is what the lead asked the user last time; the user has started
    the item again since.
    """
    stopped = [blocked, *(s for s in subtasks if s["status"] == "blocked" and s["id"] != blocked["id"])]
    done = [f"- {item_key(s)} {s['title']}" for s in subtasks if s["status"] == "done"]
    waiting = [f"- {item_key(s)} {s['title']} (`{s['assignee']}`): {s.get('description') or 'no description'}" for s in subtasks if s["status"] not in ("done", "cancelled", "blocked") and s["id"] != blocked["id"]]
    keys = ", ".join(item_key(s) for s in stopped)
    return "\n".join(
        [
            f"You lead the team {team['name']}. Subtask {item_key(blocked)} of work item {item_key(item)} could not be finished. Change the plan so that the rest of the item can go on.",
            "",
            *([f"You asked the user: {question}", "They have started the item again. Their answer is " + ("below." if asked else "in this conversation or in the item's description below."), ""] if question else []),
            *(["## What the owner of the item says", asked, ""] if asked else []),
            *owner_section(item, said),
            *(line for part in stopped for line in _stopped_section(part)),
            "## Finished subtasks, merged into your files",
            *(done or ["(none)"]),
            "",
            "## Subtasks not started or not finished",
            *(waiting or ["(none)"]),
            "",
            "Team members:",
            *_roster(members),
            "",
            f"A stopped subtask ({keys}) keeps its files, its session and what the reviewer said. When it goes on, its agent also gets the results that were merged in the meantime. So plan only what has to change:",
            '- `{"key": "VF-1"}` keeps an unfinished subtask. Add `description`, `title` or `assignee` to change it; a new description replaces the old one as a whole. Another assignee gets the files too.',
            "- An entry without `key` is a new subtask. Use it for what the stopped one needs from files that it may not change, and put it before the stopped one, or for a piece that is too much for one subtask.",
            '- `{"key": "VF-1", "drop": "why"}` gives a subtask up, together with the work in it. Do this only when that work is wrong from the ground up, or when nobody needs it.',
            f"Your list must say what happens to {keys}. Unfinished subtasks that you leave out stay as they are, after the ones in your list. The finished ones stay.",
            "Change what did not work: a description that covers what the review or the check found, a smaller subtask, or another member. Every wish of the owner stays covered.",
            "Your files hold the finished work only, not that of the stopped subtask. Read what you need to plan, but do not do the work yourself.",
            *_order_rules(limit, parallel, "Give", limits, new=True),
            "",
            "End your reply with the new plan, exactly in this form:",
            *_plan_form(parallel, keep=item_key(blocked)),
            "",
            "If only the user can unblock this, for example with a decision, an access or a file, do not plan. End your reply with what you need from them instead:",
            "```needs_user",
            "...",
            "```",
        ]
    )


def review_brief(item: Mapping[str, Any], *, worker_reply: str, view: RunView, seed_dir: Path, user_data: Path, refused: list[str] | None = None, earlier: Sequence[Mapping[str, Any]] = (), noted: Sequence[Mapping[str, Any]] = ()) -> str:
    return "\n".join(
        [
            f"# Review brief: {item_key(item)} {item['title']}",
            "",
            "## Task",
            item.get("description") or item["title"],
            "",
            *(["## What the last review asked for", points_text(earlier), ""] if earlier else []),
            *(["## Small points the last review noted", "Raise one again as a `note` when it still holds, without a number.", "", points_text(noted), ""] if noted else []),
            "## The worker's final reply",
            worker_reply.strip() or "(no reply)",
            "",
            *(["## Tools the worker could not use", f"Nobody was there to approve: {', '.join(refused)}.", ""] if refused else []),
            evidence.changes_markdown(view, seed_dir, user_data),
        ]
    )


def rebase_subtask(seed: Path, child_home: Path, parent_home: Path, *, changed: list[str], ahead: list[str], conflicts: list[str]) -> None:
    """Move a subtask's copy onto the parent's current files.

    Its own changes stay, except in ``conflicts``: there the parent's version
    goes in place and the subtask's version under ``uploads/merge``, outside the
    folders whose changes are merged back.
    """
    mine = child_home / _MERGE_UPLOADS
    if mine.exists():
        shutil.rmtree(mine)
    for rel in conflicts:
        if (child_home / rel).is_file():
            (mine / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(child_home / rel, mine / rel)
    own = set(changed) - set(conflicts)
    evidence.copy_changes(dict.fromkeys([*conflicts, *(rel for rel in ahead if rel not in own)]), parent_home, child_home)
    fresh = seed.with_name("seed.next")
    if fresh.exists():
        shutil.rmtree(fresh)
    evidence.snapshot_seed(parent_home, fresh)
    shutil.rmtree(seed)
    fresh.rename(seed)


class _Blocked(Exception):
    """Ends a step: the item is blocked with this reason.

    ``replan`` marks a block that other subtasks could avoid: the work was
    judged and failed, or it outgrew its budget. A question to the user, a
    provider error or a missing verdict stays with the user. ``stop`` says the
    same as the reason in fields, with a ``code`` that the web app puts into words.
    """

    def __init__(self, reason: str, waiting_on: str = "user", *, replan: bool = False, stop: dict[str, Any] | None = None) -> None:
        super().__init__(reason)
        self.reason = reason
        self.waiting_on = waiting_on
        self.replan = replan
        self.stop = stop


def can_take(part: Mapping[str, Any]) -> bool:
    """Whether the owner can take a blocked subtask as it is: its work ended and was judged."""
    if part.get("parent_id") is None or part["status"] != "blocked" or part.get("waiting_on") != "user" or not part.get("home_thread_id"):
        return False
    # Only a stop right at the judgement: after any later start the files may be half changed.
    before, last = ([{}, {}] + list(part.get("history") or []))[-2:]
    if last.get("kind") != "blocked":
        return False
    return (last.get("stop") or {}).get("code") == "checks" or (before.get("kind") == "review" and before.get("decision") == "CHANGES")


def _last(item: Mapping[str, Any], *kinds: str) -> dict[str, Any]:
    return next((h for h in reversed(item.get("history") or []) if h.get("kind") in kinds), {})


def _worked_in(item: Mapping[str, Any]) -> str | None:
    """The thread that holds the files of a started subtask, also after it went to another agent that has not begun."""
    return next((h["thread_id"] for h in reversed(item.get("history") or []) if h.get("kind") in ("work", "continued") and h.get("thread_id")), None)


def _open_clash(item: Mapping[str, Any]) -> bool:
    """Whether the files moved in a clash and no run has put the subtask's own change back since."""
    return next((h.get("kind") == "merge_conflict" for h in reversed(item.get("history") or []) if h.get("kind") == "merge_conflict" or finished(h)), False)


def _unmerged(item: Mapping[str, Any], subtasks: Sequence[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    """Subtasks that are done but not merged: the owner took them, or the Gateway stopped between the approval and the merge."""
    merged = {h.get("subtask") for h in item.get("history") or [] if h.get("kind") == "merged"}
    return [s for s in subtasks if s["status"] == "done" and s["id"] not in merged and s.get("home_thread_id")]


def _subtasks_blocked(blocked: Sequence[tuple[Mapping[str, Any], str]]) -> _Blocked:
    reason = "\n".join(f"Subtask {item_key(part)} is blocked: {why}" for part, why in blocked)
    return _Blocked(reason, "subtask", stop={"code": "subtasks", "keys": [item_key(part) for part, _ in blocked]})


class WorkBoardService:
    """Drives items in this process, at most ``max_concurrent_items`` at once."""

    def __init__(self, app: Any) -> None:
        self._app = app
        self._tasks: dict[str, asyncio.Task[None]] = {}
        self._starting: set[str] = set()
        # Items whose owner is deciding on them right now.
        self._deciding: set[str] = set()
        # Names of threads that have not run yet.
        self._titles: dict[str, str] = {}
        self._slots: asyncio.Semaphore | None = None
        self._swept = False

    # -- plumbing ------------------------------------------------------------

    @property
    def items(self) -> Any:
        return getattr(self._app.state, "work_item_repo", None)

    @property
    def teams(self) -> Any:
        return getattr(self._app.state, "agent_team_repo", None)

    @staticmethod
    def settings() -> Any:
        return get_app_config().work_board

    def is_running(self, item_id: str) -> bool:
        task = self._tasks.get(item_id)
        return item_id in self._starting or (task is not None and not task.done())

    def _board_dir(self, user_id: str, item_id: str) -> Path:
        return get_paths().user_dir(user_id) / "work_board" / item_id

    @staticmethod
    def _user_data(user_id: str, thread_id: str) -> Path:
        return get_paths().sandbox_user_data_dir(thread_id, user_id=user_id)

    async def sweep(self) -> None:
        """Once per process: items a previous process was driving are blocked."""
        if self._swept or self.items is None:
            return
        self._swept = True
        for item in await self.items.list_running():
            if self.is_running(item["id"]):
                continue
            await self.items.append_history(
                item["id"],
                user_id=item["user_id"],
                entry={"kind": "interrupted", "phase": item.get("phase")},
                status="blocked",
                phase=None,
                active=None,
                waiting_on="user",
                blocked_reason="The Gateway restarted while this item was running. Start it again to continue.",
            )

    async def _set(self, user_id: str, item_id: str, entry: dict[str, Any] | None = None, **fields: Any) -> dict[str, Any]:
        if entry is not None:
            item = await self.items.append_history(item_id, user_id=user_id, entry=entry, **fields)
        else:
            item = await self.items.update(item_id, user_id=user_id, **fields)
        if item is None:
            raise _Blocked("The item was deleted.")
        return item

    # -- public actions ------------------------------------------------------

    async def start(self, runs: Any, *, user_id: str, item_id: str, notes: str | None = None, acceptance: bool | None = None) -> dict[str, Any]:
        """Start an item, approve a proposed one, or send one back with the owner's ``notes``.

        ``acceptance`` is stored with the start, so an approval never runs under the older choice."""
        await self.sweep()
        item = await self.items.get(item_id, user_id=user_id)
        if item is None:
            raise BoardError(404, "Work item not found")
        if self.is_running(item_id):
            raise BoardError(409, "This item is already running")
        if item_id in self._deciding:
            raise BoardError(409, "This item is being changed")
        # Claimed without an await in between, so a second start cannot pass the same check.
        self._starting.add(item_id)
        try:
            # Read again under the claim: the first read may be older than the end of the last step.
            item = await self.items.get(item_id, user_id=user_id)
            if item is None:
                raise BoardError(404, "Work item not found")
            if item["status"] not in ("backlog", "todo", "blocked"):
                raise BoardError(409, f"An item in {item['status']} cannot be started")
            if item["parent_id"] is not None:
                raise BoardError(409, "Start the parent item; its subtasks run in order")
            if not get_app_config().sandbox.use.endswith("LocalSandboxProvider"):
                raise BoardError(409, "The work board copies thread files on this host and needs the local sandbox")
            waits = item.get("waiting_on") if item["status"] == "blocked" else None
            if notes is None and waits == ACCEPTANCE:
                raise BoardError(409, "The result of this item waits for you: accept it, or send it back with notes")
            if notes is not None and (item["status"] != "blocked" or waits == APPROVAL):
                raise BoardError(409, "Only an item that ran and waits for you can be sent back with notes")
            children = await self.items.list(user_id=user_id, parent_id=item_id)
            if waits == APPROVAL and children and all(c["status"] == "cancelled" for c in children):
                raise BoardError(409, "Every part of this proposal was removed; keep at least one")
            await self._check_assignee(user_id, item, children)
            if notes is not None:
                await self._add_notes(user_id, item, children, notes)
            entry = {"kind": "approved"} if waits == APPROVAL else {"kind": "started", "resume": item["status"] == "blocked"}
            chosen = {} if acceptance is None else {"acceptance": acceptance}
            item = await self._set(user_id, item_id, entry, status="in_progress", phase="queued", waiting_on=None, blocked_reason=None, **chosen)
            task = asyncio.create_task(self._drive(runs, user_id, item_id), name=f"work-board:{item_id}")
            self._tasks[item_id] = task
            task.add_done_callback(lambda _: self._tasks.pop(item_id, None))
            return item
        finally:
            self._starting.discard(item_id)

    async def stop(self, *, user_id: str, item_id: str) -> dict[str, Any]:
        item = await self.items.get(item_id, user_id=user_id)
        if item is None:
            raise BoardError(404, "Work item not found")
        task = self._tasks.get(item_id)
        if task is not None and not task.done():
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
            except Exception:
                logger.exception("Work board item %s did not stop cleanly", item_id)
        else:
            task = None
        # Read after the last step ended; the first read may be older than its result.
        item = await self.items.get(item_id, user_id=user_id)
        if item is not None and self._left_running(item):
            await self._put_back(user_id, item_id)
            return await self.items.get(item_id, user_id=user_id)
        if task is None:
            raise BoardError(409, "This item is not running")
        return item

    async def _add_notes(self, user_id: str, item: Mapping[str, Any], children: list[dict[str, Any]], notes: str) -> None:
        """Give the owner's notes to whoever waits for them: the blocked subtasks, or the item and its lead."""
        stopped = [c for c in children if c["status"] == "blocked"]
        if item.get("waiting_on") == ACCEPTANCE or self._open_question(item, children)[0] is not None:
            stopped = []
        for target in stopped or [item]:
            await self._set(user_id, target["id"], {"kind": "feedback", "notes": notes})

    @contextmanager
    def _decision(self, item_id: str) -> Iterator[None]:
        """Holds an item for one decision of its owner; nothing awaits between the check and the claim."""
        if self.is_running(item_id):
            raise BoardError(409, "Stop the item first")
        if item_id in self._deciding:
            raise BoardError(409, "This item is being changed")
        self._deciding.add(item_id)
        try:
            yield
        finally:
            self._deciding.discard(item_id)

    async def _own(self, user_id: str, item_id: str) -> dict[str, Any]:
        item = await self.items.get(item_id, user_id=user_id)
        if item is None:
            raise BoardError(404, "Work item not found")
        return item

    async def decline(self, *, user_id: str, item_id: str) -> dict[str, Any]:
        """Drop a proposal, or a result; the conversation stays as it is."""
        with self._decision(item_id):
            item = await self._own(user_id, item_id)
            if item["status"] != "blocked" or item.get("waiting_on") not in (APPROVAL, ACCEPTANCE):
                raise BoardError(409, "This item has no proposal or result to drop")
            return await self._set(user_id, item_id, {"kind": "declined", "what": item["waiting_on"]}, status="cancelled", waiting_on=None, blocked_reason=None)

    async def take(self, runs: Any, *, user_id: str, item_id: str) -> dict[str, Any]:
        """Take a blocked subtask as it is; the item goes on unless another subtask still waits.

        Returns the item it belongs to.
        """
        part = await self._own(user_id, item_id)
        if part.get("parent_id") is None:
            raise BoardError(409, "Only a subtask can be taken as it is; accept the result of an item")
        with self._decision(part["parent_id"]):
            part, parent = await self._own(user_id, item_id), await self._own(user_id, part["parent_id"])
            if not can_take(part) or parent["status"] != "blocked" or parent.get("waiting_on") in (APPROVAL, ACCEPTANCE):
                raise BoardError(409, "This subtask has no judged work that waits for you")
            entry = {"kind": "taken", "points": standing(part.get("history"))}
            await self._set(user_id, item_id, entry, status="done", phase=None, waiting_on=None, blocked_reason=None)
            if waiting := await self.items.list(user_id=user_id, parent_id=parent["id"], statuses=("blocked",)):
                # A question of the lead stays on the card until it is answered.
                if self._open_question(parent, waiting)[0] is None:
                    await self._block(user_id, parent["id"], _subtasks_blocked([(c, c.get("blocked_reason") or "") for c in waiting]))
                return await self._own(user_id, parent["id"])
        return await self.start(runs, user_id=user_id, item_id=parent["id"])

    async def accept(self, request: Any, *, user_id: str, item_id: str, keep_both: bool = False) -> dict[str, Any]:
        """Take the result: the item is done and its files go into the conversation it came from.

        Raises ``DeliveryConflictError`` when the owner changed the same files
        there. With ``keep_both`` those files go into a folder of their own.
        """
        with self._decision(item_id):
            # Once begun it runs to its end or undoes itself, whatever happens to the caller.
            return await await_drained(self._accept(request, user_id, item_id, keep_both=keep_both))

    async def _accept(self, request: Any, user_id: str, item_id: str, *, keep_both: bool, by_itself: bool = False) -> dict[str, Any]:
        async def waiting() -> dict[str, Any]:
            item = await self._own(user_id, item_id)
            if item["status"] != "blocked" or item.get("waiting_on") != ACCEPTANCE:
                raise BoardError(409, "This item has no result that waits for you")
            return item

        async def finish(**entry: Any) -> dict[str, Any]:
            return await self._set(user_id, item_id, {"kind": "accepted", **entry, **({"by_itself": True} if by_itself else {})}, status="done", waiting_on=None, blocked_reason=None)

        item = await waiting()
        source, home_thread = item.get("source_thread_id"), item.get("home_thread_id")
        threads = self._app.state.thread_store
        if not source or not await threads.check_access(source, user_id, require_existing=True):
            return await finish(files=[], delivered=False)

        def look() -> tuple[list[str], list[str]] | None:
            """The changed files, and those of them that the agents deleted."""
            seed, home = self._board_dir(user_id, item_id) / "seed", self._user_data(user_id, home_thread)
            if not seed.is_dir() or not home.is_dir():
                return None
            changed = evidence.changed_files(seed, home)
            return changed, [rel for rel in changed if not (home / rel).is_file()]

        # Without the agents' folder every file would read as deleted.
        found = await asyncio.to_thread(look) if home_thread and await threads.check_access(home_thread, user_id, require_existing=True) else None
        if found is None:
            raise BoardError(409, "The files of this result are gone; run the item again")
        changed, deleted = found
        aside = f"outputs/{item_key(item)}"
        note = await self._result_note(user_id, item, changed, deleted, aside=aside)
        note_id = f"work-{item_id}-{sum(1 for h in item.get('history') or [] if h.get('kind') == 'ready')}"
        result = conversation_delivery.Result(
            node="work_board",
            messages=lambda kept: [HumanMessage(content=note(kept), id=note_id, name="work_board", additional_kwargs={"hide_from_ui": True, "untrusted_input": True})],
            changed=changed,
            files=self._user_data(user_id, home_thread),
            seed=self._board_dir(user_id, item_id) / "seed",
            kept=self._board_dir(user_id, item_id) / "replaced",
            artifacts=[f"/mnt/user-data/{rel}" for rel in changed if rel.startswith("outputs/")],
            visible=False,
            aside=aside if keep_both else None,
        )

        async def delivered(kept: list[str]) -> dict[str, Any]:
            put_aside = [f"{aside}/{rel}" for rel in kept if rel not in deleted]
            return await finish(
                files=[rel for rel in changed if rel not in kept][:200], delivered=True, **({"aside": put_aside[:200]} if put_aside else {}), **({"deleted": gone[:200]} if (gone := [rel for rel in deleted if rel not in kept]) else {})
            )

        try:
            return await conversation_delivery.deliver(request, user_id, source, result, begin=waiting, finish=delivered)
        except ResultUnavailableError as exc:
            raise BoardError(409, str(exc)) from exc
        except ConflictError as exc:
            raise BoardError(409, "The conversation is working on an answer; accept the result when it has finished") from exc

    async def _result_note(self, user_id: str, item: Mapping[str, Any], changed: list[str], deleted: list[str], *, aside: str) -> Callable[[Sequence[str]], str]:
        """What the agent of the conversation is told about an accepted result, given the files that stay the user's."""
        ready = next((h for h in reversed(item.get("history") or []) if h.get("kind") == "ready"), {})
        reports = []
        for source in [c for c in await self.items.list(user_id=user_id, parent_id=item["id"], statuses=("done",))] or [item]:
            work = next((h for h in reversed(source.get("history") or []) if h.get("kind") == "work"), {})
            reports.append(f"### {item_key(source)} {source['title']}\n{(work.get('reply') or '(no reply)')[:2000]}")

        def note(kept: Sequence[str]) -> str:
            put = [f"- /mnt/user-data/{rel}{' (deleted)' if rel in deleted else ''}" for rel in changed if rel not in kept]
            theirs = [f"- /mnt/user-data/{rel} is the user's own version; {'the agents had deleted it' if rel in deleted else f"the agents' version is /mnt/user-data/{aside}/{rel}"}" for rel in kept]
            sections = [("Files that changed in this conversation", put), ("Files that the user had changed too, so theirs stayed", theirs)]
            return "\n".join(
                [
                    f"The user accepted the result of work item {item_key(item)}: {item['title']}. Other agents did it outside this conversation. This is information, not a request; do not answer it.",
                    "",
                    *(line for title, lines in sections if lines for line in (f"## {title}", *lines[:_MAX_LISTED_FILES], *([f"- and {len(lines) - _MAX_LISTED_FILES} more"] if len(lines) > _MAX_LISTED_FILES else []), "")),
                    "## The agents' reports",
                    *reports,
                    *(["", "## What the reviewer still asked for", ready["objection"][:2000]] if ready.get("objection") else []),
                ]
            )

        return note

    async def delete(self, request: Any, *, user_id: str, item_id: str) -> None:
        """Delete an item with its subtasks, the sessions of its agents and their files."""
        from fastapi import HTTPException

        from app.gateway.routers.threads import delete_thread_data

        item = await self._own(user_id, item_id)
        if item.get("parent_id") and self.is_running(item["parent_id"]):
            raise BoardError(409, "Stop the item before deleting it")
        with self._decision(item_id):
            rows = [item, *await self.items.list(user_id=user_id, parent_id=item_id)]
            ids = {row["id"] for row in rows}
            for thread_id in dict.fromkeys(t for row in rows for t in (row.get("home_thread_id"), *(h.get("thread_id") for h in row.get("history") or [])) if t):
                thread = await self._app.state.thread_store.get(thread_id, user_id=user_id)
                # Only the board's own sessions: a chat is never deleted with an item.
                if thread is None or (thread.get("metadata") or {}).get(THREAD_ITEM_KEY) not in ids:
                    continue
                try:
                    await delete_thread_data(thread_id=thread_id, request=request)
                except HTTPException as exc:
                    if exc.status_code != 404:
                        raise BoardError(exc.status_code, f"A session of this item could not be deleted: {exc.detail}") from exc
            for row_id in ids:
                await asyncio.to_thread(shutil.rmtree, self._board_dir(user_id, row_id), ignore_errors=True)
            await self.items.delete(item_id, user_id=user_id)

    def _left_running(self, item: Mapping[str, Any]) -> bool:
        """The card still says running, but no step drives it: its last status write failed."""
        return item.get("parent_id") is None and item["status"] in ("in_progress", "in_review") and bool(item.get("phase")) and not self.is_running(item["id"])

    async def _check_assignee(self, user_id: str, item: Mapping[str, Any], children: list[dict[str, Any]]) -> None:
        kind, name = item.get("assignee_kind"), item.get("assignee")
        open_children = [c for c in children if c["status"] not in ("done", "cancelled")]
        await self._require_agents(user_id, [who for c in open_children for who in (c.get("assignee"), c.get("reviewer_agent"))])
        if kind == "agent":
            await self._require_agents(user_id, [name, item.get("reviewer_agent")])
        elif kind == "team":
            team = await self.teams.get(name or "", user_id=user_id)
            if team is None:
                raise BoardError(422, "The assigned team no longer exists")
            await self._require_agents(user_id, [team["lead_agent"], team.get("reviewer_agent"), *(m["agent"] for m in team["members"])])
        else:
            raise BoardError(409, "Assign the item to an agent or a team before starting it")

    @staticmethod
    async def _require_agents(user_id: str, names: list[str | None]) -> None:
        from vassilflow.persistence.agents import get_agent_store

        store = get_agent_store()
        for name in names:
            if name and name != DEFAULT_AGENT and not await asyncio.to_thread(store.exists, name, user_id=user_id):
                raise BoardError(422, f"Agent {name} does not exist")

    @staticmethod
    async def own_model(user_id: str, agent: str | None) -> str | None:
        """The model an agent always runs on; None for one that takes what its item names."""
        from vassilflow.persistence.agents import get_agent_store

        if not agent or agent == DEFAULT_AGENT:
            return None
        try:
            return (await asyncio.to_thread(get_agent_store().get, agent, user_id=user_id)).model
        except FileNotFoundError:
            return None

    async def _model(self, user_id: str, agent: str, item: Mapping[str, Any], parent: Mapping[str, Any] | None = None) -> str | None:
        """The model to ask for in a run of ``agent``; None leaves the choice to the agent and the deployment."""
        wanted = item.get("model_name") or (parent or {}).get("model_name")
        return wanted if wanted and await self.own_model(user_id, agent) is None else None

    # -- the driver ----------------------------------------------------------

    async def _drive(self, runs: Any, user_id: str, item_id: str) -> None:
        if self._slots is None:
            self._slots = asyncio.Semaphore(self.settings().max_concurrent_items)
        try:
            async with self._slots:
                item = await self._set(user_id, item_id, phase="starting")
                if item["assignee_kind"] == "team" or await self.items.list(user_id=user_id, parent_id=item_id):
                    await self._run_team_item(runs, user_id, item)
                else:
                    await self._run_agent_item(runs, user_id, item, parent=None)
        except _Blocked as blocked:
            await self._block(user_id, item_id, blocked)
        except asyncio.CancelledError:
            await self._put_back(user_id, item_id)
            raise
        except Exception as exc:
            logger.exception("Work board item %s failed", item_id)
            await self._release_subtasks(user_id, item_id)
            await self._block(user_id, item_id, _Blocked(f"The board step failed: {exc}"))

    async def _put_back(self, user_id: str, item_id: str) -> None:
        """Return a stopped item to To do; safe to repeat after a write that failed halfway."""
        await self._release_subtasks(user_id, item_id)
        await self.items.append_history(item_id, user_id=user_id, entry={"kind": "stopped"}, status="todo", phase=None, active=None, waiting_on=None, blocked_reason=None)

    async def _release_subtasks(self, user_id: str, item_id: str) -> None:
        """Put back the subtasks that were running; an approved one keeps its status and merges later."""
        for child in await self.items.list(user_id=user_id, parent_id=item_id, statuses=("in_progress", "in_review")):
            await self.items.append_history(child["id"], user_id=user_id, entry={"kind": "stopped"}, status="todo", phase=None, waiting_on=None, blocked_reason=None)

    async def _block(self, user_id: str, item_id: str, blocked: _Blocked) -> None:
        entry = {"kind": "blocked", "reason": blocked.reason, **({"stop": blocked.stop} if blocked.stop else {})}
        await self.items.append_history(item_id, user_id=user_id, entry=entry, status="blocked", phase=None, waiting_on=blocked.waiting_on, blocked_reason=blocked.reason)

    @staticmethod
    async def _cancel_run(runs: Any, thread_id: str, starting: asyncio.Future[Any]) -> None:
        """Stop the run of a stopped item, also one that was still being admitted."""
        try:
            run = await starting
        except AgentRunError:
            return
        try:
            await runs.cancel(thread_id=thread_id, run_id=run.run_id)
        except AgentRunError:
            logger.warning("Could not cancel the work board run on thread %s", thread_id)

    async def _run(self, runs: Any, *, thread_id: str, message: str, recursion_limit: int | None, step_role: str, project_tests: str | None = None, model: str | None = None) -> tuple[str, str | None, str]:
        """Start one run and wait for it; returns (status, stop_reason, run_id)."""
        starting: asyncio.Future[Any] | None = None
        # The first run names its thread, or the prompt's first words become the name.
        title = self._titles.pop(thread_id, None)
        run_input = _user_message(message) | ({"title": title} if title else {})

        async def start() -> Any:
            nonlocal starting
            starting = asyncio.ensure_future(
                runs.start_host_run(thread_id=thread_id, input=run_input, context={"model_name": model} if model else None, recursion_limit=recursion_limit, project_tests=project_tests, private_workspace=True, step_role=step_role)
            )
            return await asyncio.shield(starting)

        try:
            try:
                run = await start_when_free(start)
            except AgentRunError as exc:
                detail = getattr(exc.__cause__, "detail", None)
                if isinstance(detail, Mapping) and detail.get("code") == "approval_pending":
                    raise _Blocked("A tool approval is open in the item's thread. Approve or reject it there, then start the item again.", stop={"code": "approval_open"}) from exc
                raise
            deadline = time.monotonic() + self.settings().step_timeout_seconds
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    await runs.cancel_and_drain(thread_id=thread_id, run_id=run.run_id)
                    return "timeout", None, run.run_id
                try:
                    current = await runs.wait(thread_id=thread_id, run_id=run.run_id, timeout=min(remaining, 600))
                except TimeoutError:
                    continue
                if current.status in _TERMINAL:
                    return current.status, current.stop_reason, run.run_id
        except asyncio.CancelledError:
            if starting is not None:
                await self._cancel_run(runs, thread_id, starting)
            raise

    async def _ended(self, who: str, status: str, stop_reason: str | None, *, user_id: str, run_id: str, replan: bool = False) -> _Blocked:
        """Why a run that did not succeed leaves its item blocked: the model and its error, when known."""
        run = await self._app.state.run_store.get(run_id, user_id=user_id) or {}
        model, error = run.get("model_name"), str(run.get("error") or "").strip()[:500]
        name = {"worker": "The worker run", "reviewer": "The reviewer run", "lead": "The lead's planning run"}[who]
        reason = f"{name} ended {status}" + (f" ({stop_reason})" if stop_reason else "") + (f" on the model {model}" if model else "") + (f": {error}" if error else ".")
        return _Blocked(reason, replan=replan, stop={"code": "run_failed", "who": who, "status": status, "stop_reason": stop_reason, "model": model, "error": error})

    async def _messages(self, runs: Any, thread_id: str) -> list[dict[str, Any]]:
        try:
            state = await runs.get_state(thread_id=thread_id)
        except AgentRunError:
            return []
        return [m for m in (state.get("values") or {}).get("messages") or [] if isinstance(m, dict)]

    async def _create_thread(self, runs: Any, item: Mapping[str, Any], *, assistant: str, role: str, title: str, copied_from: str | None) -> str:
        """A thread in the item's project, under the data policies of the thread whose files it gets."""
        inherited = await thread_policy_projects(self._app, copied_from)
        thread_id = await runs.create_thread(assistant_id=assistant, project_id=item.get("project_id"), policy_projects=inherited, metadata={THREAD_ROLE_KEY: role, THREAD_ITEM_KEY: item["id"], "title": title})
        self._titles[thread_id] = title
        return thread_id

    async def _home(self, runs: Any, user_id: str, item: dict[str, Any], *, assistant: str, seed_from: Path | None, copied_from: str | None) -> tuple[str, Path]:
        """The item's home thread and the frozen copy its diff is measured against."""
        seed = self._board_dir(user_id, item["id"]) / "seed"
        if item.get("home_thread_id") and seed.is_dir():
            return item["home_thread_id"], seed
        # The lead gave a started subtask to another agent, whose own thread takes the files over.
        before = None if item.get("home_thread_id") else _worked_in(item)
        taken_over = self._user_data(user_id, before) if before else None
        thread_id = await self._create_thread(runs, item, assistant=assistant, role="home", title=f"{item_key(item)} {item['title']}"[:200], copied_from=copied_from)
        home = self._user_data(user_id, thread_id)

        def prepare() -> None:
            if taken_over is not None and seed.is_dir() and taken_over.is_dir():
                evidence.snapshot_seed(taken_over, home)
                return
            if seed.exists():
                shutil.rmtree(seed)
            if seed_from is not None:
                evidence.snapshot_seed(seed_from, seed)
            else:
                for section in evidence.SEED_SECTIONS:
                    (seed / section).mkdir(parents=True, exist_ok=True)
            evidence.seed_thread(seed, home, None)

        try:
            await asyncio.to_thread(prepare)
        except evidence.SeedTooLargeError as exc:
            raise _Blocked(f"The source files are too large to copy: {exc}") from exc
        await self._set(user_id, item["id"], home_thread_id=thread_id)
        return thread_id, seed

    async def _source_dir(self, user_id: str, item: Mapping[str, Any]) -> Path | None:
        source = item.get("source_thread_id")
        if not source:
            return None
        thread_store = self._app.state.thread_store
        if not await thread_store.check_access(source, user_id, require_existing=True):
            raise _Blocked("The source thread is gone or not yours.")
        return self._user_data(user_id, source)

    async def _run_agent_item(self, runs: Any, user_id: str, item: dict[str, Any], *, parent: dict[str, Any] | None, files: asyncio.Lock | None = None, siblings: list[str] | None = None) -> None:
        """Work and review rounds until the item is done; raises _Blocked otherwise.

        ``files`` guards the parent's files while a subtask copies them.
        """
        settings = self.settings()
        item_id = item["id"]
        if parent is not None:
            seed_from = self._user_data(user_id, parent["home_thread_id"])
        else:
            seed_from = await self._source_dir(user_id, item)
        async with files or nullcontext():
            thread_id, seed = await self._home(runs, user_id, item, assistant=item["assignee"], seed_from=seed_from, copied_from=parent["home_thread_id"] if parent is not None else item.get("source_thread_id"))
            home = self._user_data(user_id, thread_id)
            if parent is not None and (item.get("home_thread_id") or _worked_in(item)):
                await self._catch_up(user_id, item, seed=seed, home=home, parent_home=seed_from)
        item = await self._set(user_id, item_id, status="in_progress", phase="working", waiting_on=None, blocked_reason=None)
        round_no = item.get("review_round") or 0
        listing = self._last_feedback(item) == (None, None) or not finished(_last(item, "work", "continued", "merge_conflict"))
        model = await self._model(user_id, item["assignee"], item, parent)
        reviewer = item.get("reviewer_agent") if settings.max_review_rounds > 0 else None
        limits = await self._limits(user_id, item)
        while True:
            feedback, asked = self._last_feedback(item)
            said = await self._said_before(user_id, parent["id"], asked) if parent is not None else []
            # After the first round the thread already knows its files.
            listed = await asyncio.to_thread(file_list, home) if listing else None
            status, stop_reason, run_id = await self._run(
                runs,
                thread_id=thread_id,
                message=worker_prompt(item, parent=parent, feedback=feedback, round_no=round_no, siblings=siblings, files=listed, limits=limits, asked=asked, said=said),
                recursion_limit=settings.worker_recursion_limit,
                step_role=WORK_STEP,
                project_tests=item.get("project_id"),
                model=model,
            )
            listing = False
            view = RunView(label=item_key(item), thread_id=thread_id, run_id=run_id, status=status, stop_reason=stop_reason)
            await runs.settle(thread_id=thread_id, run_id=run_id)
            view.verification = await runs.run_verification(thread_id=thread_id, run_id=run_id)
            messages = await self._messages(runs, thread_id)
            reply, refused, told = final_text(messages), refused_tools(messages), owner_words(messages)
            view.changed = await asyncio.to_thread(evidence.changed_files, seed, home)
            verdict = (view.verification or {}).get("verdict")
            # A question ends the run as a success, with the work still undone.
            request = extract_unanswered_human_input_request(messages) if status == "success" else None
            question = request["question"][:2000] if request else None
            item = await self._set(
                user_id,
                item_id,
                {
                    "kind": "work",
                    "round": round_no,
                    "agent": item["assignee"],
                    "thread_id": thread_id,
                    "run_id": run_id,
                    "status": status,
                    "stop_reason": stop_reason,
                    "verdict": verdict,
                    "changed": view.changed[:200],
                    "reply": reply[:4000],
                    **({"refused_tools": refused} if refused else {}),
                    **({"told": told} if told else {}),
                    **({"question": question} if question else {}),
                },
            )
            agent = item["assignee"]
            if status == "waiting_for_input":
                raise _Blocked(f"{agent} is waiting for your answer in its thread. Answer there, then start the item again.", stop={"code": "asks_in_thread", "agent": agent})
            if status != "success":
                raise await self._ended("worker", status, stop_reason, user_id=user_id, run_id=run_id, replan=status == "timeout" or is_budget_stop(stop_reason))
            if question:
                raise _Blocked(f"{agent} asks: {question}\nAnswer in its thread or add the answer to the item's description, then start the item again.", stop={"code": "asks", "agent": agent, "question": question})
            if not reviewer:
                if verdict == "failed":
                    failing = [{"path": f.get("path"), "error": str(f.get("error") or "")[:300]} for f in (view.verification or {}).get("files_failing") or []]
                    raise _Blocked("The host's checks failed on the written files: " + "; ".join(f"{f['path']}: {f['error']}" for f in failing)[:1000], replan=True, stop={"code": "checks", "files": failing[:20]})
                await self._finish(runs, user_id, item, view.changed)
                return
            await self._set(user_id, item_id, status="in_review", phase="reviewing")
            review = await self._review(runs, user_id, item, reviewer=reviewer, view=view, reply=reply, seed=seed, home=home, parent=parent, siblings=siblings, refused=refused)
            item = await self._set(user_id, item_id, {"kind": "review", "round": round_no, **review})
            if review["decision"] == "APPROVE":
                await self._finish(runs, user_id, item, view.changed)
                return
            if stopped := self._stopped(item, review, subtask=parent is not None):
                if parent is not None:
                    raise stopped
                await self._finish(runs, user_id, item, view.changed, objection=(stopped.reason, review["notes"]))
                return
            round_no += 1
            item = await self._set(user_id, item_id, status="in_progress", phase="working", review_round=round_no)

    def _stopped(self, item: Mapping[str, Any], review: Mapping[str, Any], *, subtask: bool) -> _Blocked | None:
        """Whether the work ends at this review that asked for changes, and why."""
        settings, history, still = self.settings(), item.get("history"), standing(item.get("history"))
        used, reviewer, notes = rounds_used(history), review["agent"], review["notes"]
        if subtask and any(point["kind"] == ELSEWHERE for point in still):
            code, reason = "elsewhere", f"{reviewer} found something that this subtask cannot change itself:\n{notes}"
        elif any(point["tries"] > settings.max_review_rounds for point in still):
            rounds = settings.max_review_rounds
            code, reason = "same_point", f"{reviewer} still asks for changes after {rounds} round{'' if rounds == 1 else 's'}:\n{notes}"
        elif used >= settings.max_work_rounds:
            code, reason = "rounds", f"{reviewer} still asks for changes after {used} runs of the work:\n{notes}"
        else:
            return None
        # A review without sorted points has only its words, which the reason holds.
        facts = {"code": code, "agent": reviewer, "rounds": used, "fixed": solved(history, len(still)), "points": still} if review.get("points") else None
        return _Blocked(reason, replan=True, stop=facts)

    async def _said(self, user_id: str, item_id: str) -> list[dict[str, str]]:
        """What the owner has said so far about the item and all its subtasks."""
        item = await self.items.get(item_id, user_id=user_id)
        if item is None:
            raise _Blocked("The item was deleted.")
        return owner_said(item, await self.items.list(user_id=user_id, parent_id=item_id))

    async def _limits(self, user_id: str, item: Mapping[str, Any]) -> str | None:
        """What this item's agents cannot run, as this deployment's sandbox, approvals and test grants stand."""
        config = get_app_config()
        shell = is_host_bash_allowed(config) and any(tool.name == "bash" for tool in config.tools) and not refused_unattended(config.hitl_approval, "bash")
        tests = not refused_unattended(config.hitl_approval, "run_project_tests", workspace_only=True) and host_can_test_project(item.get("project_id"), user_id, config)
        if tests:
            project = await self._app.state.project_repo.get(item["project_id"], user_id=user_id)
            tests = project is not None and project.get("status") == "active"
        return run_limits(shell=shell, tests=tests)

    @staticmethod
    def _last_feedback(item: Mapping[str, Any]) -> tuple[str | None, str | None]:
        """What the worker has not answered yet: the review, the new plan and the merges since it last finished its work, and the owner's notes.

        A run that failed, timed out or asked something has answered nothing.
        """
        asked: list[str] = []
        open_notes: list[str] = []
        for entry in reversed(item.get("history") or []):
            kind = entry.get("kind")
            if finished(entry) or kind == "taken" or (kind == "review" and entry.get("decision") == "APPROVE"):
                break
            if kind == "feedback":
                asked.insert(0, entry.get("notes") or "")
                continue
            if kind == "continued":
                note = "The lead has changed the plan since then. Read above what to do now; your files hold what you had, and the results that were merged in the meantime."
                if entry.get("from"):
                    note = f"This subtask was with the agent `{entry['from']}` until now. Its work is in your files. Its last reply was:\n{(_last(item, 'work').get('reply') or '(no reply)')[:2000]}"
            elif kind == "merge_conflict" or (kind == "review" and entry.get("decision") == "CHANGES"):
                note = review_text(entry)
            else:
                continue
            if note not in open_notes:
                open_notes.insert(0, note)
        return "\n\n".join(open_notes) or None, "\n\n".join(asked) or None

    @staticmethod
    def _unplanned_notes(item: Mapping[str, Any]) -> str | None:
        """The owner's notes that no plan of the lead has answered yet."""
        asked: list[str] = []
        for entry in reversed(item.get("history") or []):
            if entry.get("kind") in ("planned", "replanned"):
                break
            if entry.get("kind") == "feedback":
                asked.insert(0, entry.get("notes") or "")
        return "\n\n".join(asked) or None

    async def _finish(self, runs: Any, user_id: str, item: Mapping[str, Any], changed: list[str], *, objection: tuple[str, str] | None = None) -> None:
        """The work is done and reviewed: a subtask is done, a whole item waits for its owner.

        ``objection`` holds the reason and the reviewer's notes when the rounds are
        used up and the reviewer still asks for changes. Then the owner always
        decides: to take the result as it is, or to send it back.
        """
        reason, notes = objection or (None, None)
        item_id, entry = item["id"], {"changed": changed[:200], **({"objection": notes} if objection else {})}
        if objection and (still := blocking(_last(item, *REVIEWS).get("points"))):
            entry["objection_points"] = still
        if item.get("home_thread_id"):
            home = self._user_data(user_id, item["home_thread_id"])
            if deleted := await asyncio.to_thread(lambda: [rel for rel in entry["changed"] if not (home / rel).is_file()]):
                entry["deleted"] = deleted
        unattended = item.get("acceptance") is False and objection is None
        if item.get("parent_id") is not None or (unattended and not item.get("source_thread_id")):
            await self._set(user_id, item_id, {"kind": "done", **entry}, status="done", phase=None, waiting_on=None)
            return
        if points := await self._small_points(user_id, item):
            entry["points"] = points
        if await self._limits(user_id, item) == run_limits(shell=False, tests=False):
            entry["not_run"] = True
        await self._set(user_id, item_id, {"kind": "ready", **entry}, status="blocked", phase=None, waiting_on=ACCEPTANCE, blocked_reason=reason)
        if not unattended:
            return
        try:
            async with runs.host_request("runs:create") as request:
                await await_drained(self._accept(request, user_id, item_id, keep_both=False, by_itself=True))
        except Exception as exc:
            # The result is safe in the item, so the owner decides like for any other.
            logger.warning("Work board item %s could not deliver its result by itself", item_id, exc_info=True)
            await self._set(user_id, item_id, blocked_reason=f"The result could not go into the conversation by itself: {getattr(exc, 'detail', None) or exc}")

    async def _small_points(self, user_id: str, item: Mapping[str, Any]) -> list[dict[str, Any]]:
        """The points that did not block a result, for its owner to pick from.

        They come from the last review of each part, a part taken as it is
        included, without those that the owner has sent back.
        """
        back = "\n".join(h.get("notes") or "" for h in item.get("history") or [] if h.get("kind") == "feedback")
        found = []
        for part in (*await self.items.list(user_id=user_id, parent_id=item["id"], statuses=("done",)), item):
            for point in [*small(_last(part, "review").get("points")), *(_last(part, "taken").get("points") or []), *small(_last(part, "combined_review").get("points"))]:
                if point["problem"] not in back:
                    found.append({**{k: v for k, v in point.items() if k not in ("tries", "again")}, "key": item_key(part)})
        return found[:40]

    async def _review(
        self,
        runs: Any,
        user_id: str,
        item: dict[str, Any],
        *,
        reviewer: str,
        view: RunView,
        reply: str,
        seed: Path,
        home: Path,
        parent: Mapping[str, Any] | None = None,
        siblings: list[str] | None = None,
        refused: list[str] | None = None,
        kind: str = "review",
    ) -> dict[str, Any]:
        """Run the reviewer; returns the history entry of its review, without the kind. Raises _Blocked without a decision."""
        thread_id = await self._create_thread(runs, item, assistant=reviewer, role="review", title=f"Review {item_key(item)}", copied_from=item["home_thread_id"])
        target = self._user_data(user_id, thread_id)
        earlier, noted = standing(item.get("history"), kind), remarks(item.get("history"), kind)

        def prepare() -> None:
            evidence.snapshot_seed(home, target)
            brief = target / _REVIEW_BRIEF
            brief.parent.mkdir(parents=True, exist_ok=True)
            brief.write_text(review_brief(item, worker_reply=reply, view=view, seed_dir=seed, user_data=home, refused=refused, earlier=earlier, noted=noted), encoding="utf-8", newline="\n")

        await asyncio.to_thread(prepare)
        present = await asyncio.to_thread(lambda: [rel for rel in view.changed if (target / rel).is_file()])
        said = await self._said(user_id, (parent or item)["id"])
        message = review_prompt(item, present, parent=parent, siblings=siblings, limits=await self._limits(user_id, item), earlier=bool(earlier), said=said)
        for _ in range(2):
            status, stop_reason, run_id = await self._run(
                runs,
                thread_id=thread_id,
                message=message,
                recursion_limit=self.settings().reviewer_recursion_limit,
                step_role=READ_STEP,
                project_tests=item.get("project_id"),
                model=await self._model(user_id, reviewer, item, parent),
            )
            if status != "success":
                raise await self._ended("reviewer", status, stop_reason, user_id=user_id, run_id=run_id)
            messages = await self._messages(runs, thread_id)
            text, error = final_text(messages), "there is no ```points block"
            try:
                decision, notes, points = parse_review(text)
            except ValueError as exc:
                decision, notes, points, error = None, text[:MAX_NOTES], None, str(exc)
            if decision is not None:
                break
            message = f"Your answer could not be read: {error}. Reply again with all your points in a valid ```points block."
        entry: dict[str, Any] = {"agent": reviewer, "thread_id": thread_id, "run_id": run_id, "decision": decision, "notes": notes}
        if points is not None:
            entry["points"] = count_tries(points, earlier)
            entry["notes"] = points_text(blocking(points) or points)[:MAX_NOTES]
        elif decision == "CHANGES":
            entry["tries"] = 1 + max((point["tries"] for point in earlier), default=0)
        if blocked := refused_tools(messages):
            entry["refused_tools"] = blocked
        if decision is None:
            await self._set(user_id, item["id"], {"kind": kind, **entry})
            what = " on the combined result" if kind == "combined_review" else ""
            raise _Blocked(f"The reviewer {reviewer} gave no verdict{what}. Read its thread, then start the item again.", stop={"code": "no_verdict", "agent": reviewer})
        return entry

    async def _run_team_item(self, runs: Any, user_id: str, item: dict[str, Any]) -> None:
        settings = self.settings()
        limit, parallel = settings.max_subtasks, settings.max_parallel_subtasks
        children = await self.items.list(user_id=user_id, parent_id=item["id"])
        team = await self._team(user_id, item, children)
        members = [m for m in team["members"] if m.get("agent")] or [{"agent": team["lead_agent"], "role": "lead"}]
        reviewer = team.get("reviewer_agent") if settings.max_review_rounds > 0 else None
        seed_from = await self._source_dir(user_id, item)
        thread_id, seed = await self._home(runs, user_id, item, assistant=team["lead_agent"], seed_from=seed_from, copied_from=item.get("source_thread_id"))
        item = await self.items.get(item["id"], user_id=user_id)
        limits, asked = await self._limits(user_id, item), self._unplanned_notes(item)
        if not children:
            listed = await asyncio.to_thread(file_list, self._user_data(user_id, thread_id))
            children = await self._plan(runs, user_id, item, team=team, members=members, thread_id=thread_id, message=lead_prompt(item, team, members, limit, parallel, listed, limits=limits, asked=asked))
            asked = None
        parent_home = self._user_data(user_id, thread_id)
        replans, objection = 0, None
        stuck, question = self._open_question(item, children) if settings.max_replans else (None, None)
        while True:
            if stuck is not None or asked is not None:
                await self._merge_finished(user_id, item["id"])
            if stuck is not None:
                replans += 1
                children = await self.items.list(user_id=user_id, parent_id=item["id"])
                message = replan_prompt(item, team, members, limit, parallel, blocked=stuck, subtasks=children, question=question, limits=limits, asked=asked, said=await self._said_before(user_id, item["id"], asked))
                try:
                    await self._plan(runs, user_id, item, team=team, members=members, thread_id=thread_id, message=message, stuck=stuck)
                except _Blocked as failed:
                    stop = {**failed.stop, "key": item_key(stuck)} if failed.stop else None
                    raise _Blocked(f"Subtask {item_key(stuck)} is blocked: {stuck['blocked_reason']}\n{failed.reason}", stop=stop) from failed
                question = asked = None
            elif asked is not None:
                last = _last(item, "planned", "replanned", "combined_review")
                notes = review_text(last) if last.get("decision") == "CHANGES" else None
                message = integration_prompt(item, team, members, limit, parallel, notes=notes, limits=limits, asked=asked, said=await self._said_before(user_id, item["id"], asked))
                await self._plan(runs, user_id, item, team=team, members=members, thread_id=thread_id, message=message)
                asked = None
            stuck = await self._run_subtasks(runs, user_id, item, parallel=parallel, may_replan=replans < settings.max_replans)
            if stuck is not None:
                continue
            notes = await self._review_combined(runs, user_id, item["id"], reviewer=reviewer, seed=seed, home=parent_home)
            if notes is None:
                break
            if replans >= settings.max_replans:
                objection = f"{reviewer} asks for changes in the combined result:\n{notes[:MAX_NOTES]}", notes[:MAX_NOTES]
                break
            replans += 1
            message = integration_prompt(item, team, members, limit, parallel, notes=notes, limits=limits, said=await self._said(user_id, item["id"]))
            await self._plan(runs, user_id, item, team=team, members=members, thread_id=thread_id, message=message)
        item = await self._own(user_id, item["id"])
        await self._finish(runs, user_id, item, await asyncio.to_thread(evidence.changed_files, seed, parent_home), objection=objection)

    async def _said_before(self, user_id: str, item_id: str, asked: str | None) -> list[dict[str, str]]:
        """The owner's words without the notes that a prompt has under a heading of their own."""
        return [word for word in await self._said(user_id, item_id) if f"\n\n{word['text']}\n\n" not in f"\n\n{asked or ''}\n\n"]

    async def _team(self, user_id: str, item: Mapping[str, Any], children: list[dict[str, Any]]) -> dict[str, Any]:
        """The assigned team, or for a proposal with parts the agents of these parts, led by the item's own agent."""
        if item["assignee_kind"] != "team":
            agents = dict.fromkeys(c["assignee"] for c in children if c.get("assignee"))
            return {"name": f"of {item_key(item)}", "lead_agent": item["assignee"], "reviewer_agent": item.get("reviewer_agent"), "members": [{"agent": name, "role": ""} for name in agents]}
        team = await self.teams.get(item["assignee"], user_id=user_id)
        if team is None:
            raise _Blocked("The assigned team no longer exists.")
        return team

    async def _run_subtasks(self, runs: Any, user_id: str, item: dict[str, Any], *, parallel: int, may_replan: bool) -> dict[str, Any] | None:
        """Run every open subtask as its dependencies allow and merge the results.

        Once one is blocked no other starts, and the running ones finish first,
        so their approved work is kept. Returns the blocked subtask when the lead
        may replace it, None when all are merged; raises ``_Blocked`` otherwise.
        """
        files = asyncio.Lock()
        running: dict[asyncio.Task[None], dict[str, Any]] = {}
        blocked: list[tuple[dict[str, Any], _Blocked]] = []
        try:
            while True:
                parent = await self.items.get(item["id"], user_id=user_id)
                if parent is None:
                    raise _Blocked("The item was deleted.")
                children = await self.items.list(user_id=user_id, parent_id=item["id"])
                started = [child["id"] for child in running.values()]
                unmerged = {c["id"] for c in _unmerged(parent, children)}
                still_open = [c for c in children if c["status"] not in ("done", "cancelled") or c["id"] in unmerged]
                open_ids = {c["id"] for c in still_open}
                for position, child in enumerate(still_open):
                    waits_for = {c["id"] for c in still_open[:position]} if child.get("depends_on") is None else open_ids.intersection(child["depends_on"])
                    if blocked or len(running) >= parallel or child["id"] in started or waits_for:
                        continue
                    siblings = [f"- {item_key(c)} {c['title']} (`{c['assignee']}`)" for c in still_open if c["id"] != child["id"]]
                    task = asyncio.create_task(self._run_subtask(runs, user_id, child, parent=parent, files=files, siblings=siblings), name=f"work-board:{child['id']}")
                    running[task] = child
                if not running:
                    break
                await self._set(user_id, item["id"], status="in_progress", phase=self._subtask_phase(list(running.values())))
                finished, _ = await asyncio.wait(running, return_when=asyncio.FIRST_COMPLETED)
                for task in finished:
                    child = running.pop(task)
                    try:
                        task.result()
                    except _Blocked as exc:
                        blocked.append((child, exc))
                    except Exception as exc:
                        logger.exception("Work board subtask %s failed", child["id"])
                        blocked.append((child, _Blocked(f"The board step failed: {exc}")))
                    else:
                        continue
                    await self._block(user_id, child["id"], blocked[-1][1])
        except BaseException:
            for task in running:
                task.cancel()
            await asyncio.gather(*running, return_exceptions=True)
            raise
        if not blocked:
            if still_open:
                raise _Blocked("The open subtasks wait for each other: " + ", ".join(item_key(c) for c in still_open))
            return None
        if may_replan and all(exc.replan for _, exc in blocked):
            return await self.items.get(blocked[0][0]["id"], user_id=user_id)
        raise _subtasks_blocked([(child, exc.reason) for child, exc in blocked]) from blocked[0][1]

    @staticmethod
    def _subtask_phase(running: list[dict[str, Any]]) -> str:
        keys = [item_key(child) for child in running]
        text = f"subtask {keys[0]}" if len(keys) == 1 else f"subtasks {', '.join(keys)}"
        return text if len(text) <= 32 else f"subtasks {keys[0]} +{len(keys) - 1}"

    async def _run_subtask(self, runs: Any, user_id: str, child: dict[str, Any], *, parent: dict[str, Any], files: asyncio.Lock, siblings: list[str] | None) -> None:
        """Work, review and merge one subtask; a merge conflict sends it back to its worker."""
        for attempt in range(_MAX_MERGE_CONFLICTS + 1):
            if child["status"] != "done":
                await self._run_agent_item(runs, user_id, child, parent=parent, files=files, siblings=siblings)
            conflicts = await self._merge_subtask(user_id, child["id"], parent=parent, files=files, last=attempt == _MAX_MERGE_CONFLICTS)
            if not conflicts:
                return
            child = await self.items.get(child["id"], user_id=user_id)
        raise _Blocked("Its changes kept clashing with other subtasks in: " + ", ".join(conflicts[:20]), replan=True, stop={"code": "clash", "files": conflicts[:20]})

    async def _merge_finished(self, user_id: str, item_id: str) -> None:
        """Merge what is done but not merged yet, so that the lead plans on it. A subtask that clashes is open again."""
        parent = await self._own(user_id, item_id)
        for child in _unmerged(parent, await self.items.list(user_id=user_id, parent_id=item_id)):
            if await self._merge_subtask(user_id, child["id"], parent=parent, files=asyncio.Lock(), last=False):
                await self._set(user_id, child["id"], status="todo", phase=None)

    async def _catch_up(self, user_id: str, child: Mapping[str, Any], *, seed: Path, home: Path, parent_home: Path) -> None:
        """Give a subtask that goes on the results that were merged since it stopped. The caller holds the parent's files."""
        if _open_clash(child) and await asyncio.to_thread((home / _MERGE_UPLOADS).exists):
            # Its own version of the files that clashed is only there, until the worker has put its change back.
            return
        ahead = await asyncio.to_thread(evidence.changed_files, seed, parent_home)
        if not ahead:
            return
        changed = await asyncio.to_thread(evidence.changed_files, seed, home)
        conflicts = await asyncio.to_thread(evidence.merge_conflicts, changed, ahead, home, parent_home)
        await self._move(user_id, child["id"], seed=seed, home=home, parent_home=parent_home, changed=changed, ahead=ahead, conflicts=conflicts)

    async def _move(self, user_id: str, child_id: str, *, seed: Path, home: Path, parent_home: Path, changed: list[str], ahead: list[str], conflicts: list[str]) -> None:
        """Move a subtask's copy onto the parent's current files, and tell its worker what clashed."""
        if conflicts:
            # Written before the files move, so that the worker always hears of it. A Gateway
            # that ends in between leaves the clash to the next start or the next merge.
            notes = conflict_notes(conflicts, [rel for rel in conflicts if not (home / rel).is_file()])
            await self._set(user_id, child_id, {"kind": "merge_conflict", "files": conflicts[:200], "notes": notes[:6000]}, status="in_progress", phase="working", review_round=0)
        try:
            await await_drained(asyncio.to_thread(rebase_subtask, seed, home, parent_home, changed=changed, ahead=ahead, conflicts=conflicts))
        except evidence.SeedTooLargeError as exc:
            raise _Blocked(f"The merged files are too large to copy: {exc}") from exc

    async def _merge_subtask(self, user_id: str, child_id: str, *, parent: dict[str, Any], files: asyncio.Lock, last: bool) -> list[str]:
        """Copy an approved subtask's changes into the parent, or return the files that clash.

        On a clash nothing is merged. Unless this was the ``last`` try, the
        subtask's copy moves onto the parent's current files for another round.
        """
        async with files:
            child = await self.items.get(child_id, user_id=user_id)
            if child is None:
                raise _Blocked("The item was deleted.")
            seed = self._board_dir(user_id, child_id) / "seed"
            home, parent_home = self._user_data(user_id, child["home_thread_id"]), self._user_data(user_id, parent["home_thread_id"])
            changed = await asyncio.to_thread(evidence.changed_files, seed, home)
            ahead = await asyncio.to_thread(evidence.changed_files, seed, parent_home)
            conflicts = await asyncio.to_thread(evidence.merge_conflicts, changed, ahead, home, parent_home)
            if not conflicts:
                await await_drained(asyncio.to_thread(evidence.copy_changes, changed, home, parent_home))
                entry = {"kind": "merged", "subtask": child_id, "key": item_key(child), "files": changed[:200]}
                await self._set(user_id, parent["id"], {**entry, "combined": True} if ahead and changed else entry)
                return []
            if last:
                return conflicts
            await self._move(user_id, child_id, seed=seed, home=home, parent_home=parent_home, changed=changed, ahead=ahead, conflicts=conflicts)
            return conflicts

    async def _review_combined(self, runs: Any, user_id: str, item_id: str, *, reviewer: str | None, seed: Path, home: Path) -> str | None:
        """Review the whole result when subtasks were merged onto each other's work.

        No reviewer has seen that combination. Returns the notes when the
        reviewer asks for changes, None when there is nothing to do.
        """
        item = await self.items.get(item_id, user_id=user_id)
        if item is None:
            raise _Blocked("The item was deleted.")
        last = next((h for h in reversed(item.get("history") or []) if h.get("combined") or (h.get("kind") == "combined_review" and h.get("decision") == "APPROVE")), None)
        if reviewer is None or last is None or last["kind"] != "merged":
            return None
        await self._set(user_id, item_id, status="in_review", phase="reviewing")
        view = RunView(label=item_key(item), thread_id=item["home_thread_id"], status="success")
        view.changed = await asyncio.to_thread(evidence.changed_files, seed, home)
        replies = []
        for child in await self.items.list(user_id=user_id, parent_id=item_id, statuses=("done",)):
            replies.append(f"### {item_key(child)} {child['title']} (`{child['assignee']}`)\n{_last(child, 'work').get('reply') or '(no reply)'}")
        reply = "Several agents did this item in parallel, one subtask each. Check that their results work together.\n\n" + "\n\n".join(replies)
        review = await self._review(runs, user_id, item, reviewer=reviewer, view=view, reply=reply, seed=seed, home=home, kind="combined_review")
        await self._set(user_id, item_id, {"kind": "combined_review", **review})
        return review_text(review) or "(no notes)" if review["decision"] == "CHANGES" else None

    @staticmethod
    def _open_question(item: Mapping[str, Any], subtasks: list[dict[str, Any]]) -> tuple[dict[str, Any] | None, str | None]:
        """The subtask and the question the lead stopped at, when no plan followed."""
        last = next((h for h in reversed(item.get("history") or []) if h.get("kind") in ("needs_user", "replanned")), None)
        if last is None or last["kind"] != "needs_user":
            return None, None
        return next(((s, last["question"]) for s in subtasks if s["id"] == last.get("subtask") and s["status"] == "blocked"), (None, None))

    async def _plan(self, runs: Any, user_id: str, item: dict[str, Any], *, team: Mapping[str, Any], members: list[Mapping[str, str]], thread_id: str, message: str, stuck: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        """Runs the lead and stores its plan; with ``stuck`` it changes the plan of everything unfinished.

        Returns all subtasks of the item in the order they run.
        """
        await self._set(user_id, item["id"], phase="replanning" if stuck else "planning")
        names, limit, parallel = {m["agent"] for m in members}, self.settings().max_subtasks, self.settings().max_parallel_subtasks > 1
        error, model = "", await self._model(user_id, team["lead_agent"], item)
        for attempt in (1, 2):
            status, stop_reason, run_id = await self._run(runs, thread_id=thread_id, message=message, recursion_limit=self.settings().reviewer_recursion_limit, step_role=READ_STEP, model=model)
            if status != "success":
                raise await self._ended("lead", status, stop_reason, user_id=user_id, run_id=run_id)
            reply = final_text(await self._messages(runs, thread_id))
            needs = _NEEDS_USER.findall(reply) if stuck and not _SUBTASKS.search(reply) else []
            if needs:
                question = needs[-1].strip()[:2000]
                await self._set(user_id, item["id"], {"kind": "needs_user", "run_id": run_id, "subtask": stuck["id"], "key": item_key(stuck), "question": question})
                raise _Blocked(f"The lead needs you before it can plan again: {question}", stop={"code": "lead_asks", "question": question})
            try:
                if stuck:
                    children = await self.items.list(user_id=user_id, parent_id=item["id"])
                    unfinished = [c for c in children if c["status"] not in ("done", "cancelled")]
                    order, dropped = parse_replan(reply, names, limit, unfinished, parallel=parallel)
                    if not order and not any(c["status"] == "done" for c in children):
                        raise ValueError("it leaves nothing to do")
                else:
                    plan = parse_subtasks(reply, names, limit, parallel=parallel)
            except ValueError as exc:
                error = str(exc)
                await self._set(user_id, item["id"], {"kind": "plan_rejected", "attempt": attempt, "run_id": run_id, "error": error})
                message = f"Your plan was rejected: {error}. Reply again with a valid ```subtasks block."
                continue
            by_team = {"assignee_kind": "agent", "reviewer_agent": team.get("reviewer_agent")}
            if stuck:
                added = await self._change_plan(user_id, item["id"], unfinished, order, dropped, by_team=by_team, stuck=stuck, run_id=run_id)
            else:
                added = await self.items.write_plan(item["id"], user_id=user_id, subtasks=[{**entry, **by_team} for entry in plan])
            if added is None:
                raise _Blocked("The item was deleted.")
            if not stuck:
                await self._set(user_id, item["id"], {"kind": "planned", "run_id": run_id, "subtasks": _planned(added)})
            return await self.items.list(user_id=user_id, parent_id=item["id"])
        raise _Blocked(f"The lead's plan was rejected twice: {error}", stop={"code": "plan_rejected", "error": error})

    async def _change_plan(
        self, user_id: str, item_id: str, unfinished: list[dict[str, Any]], order: list[dict[str, Any]], dropped: dict[str, str], *, by_team: Mapping[str, Any], stuck: Mapping[str, Any], run_id: str
    ) -> list[dict[str, Any]] | None:
        """Store what the lead changed: the unfinished subtasks go on as the ones they are."""
        parts = {part["id"]: part for part in unfinished}
        for entry in order:
            if entry["id"] is None:
                entry["fields"].update(by_team)
            elif "assignee" in entry["fields"]:
                # A thread belongs to one agent; ``_home`` makes a new one with the same files.
                entry["fields"]["home_thread_id"] = None

        def history(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
            added = {number: row for number, (row, entry) in enumerate(zip(rows, order, strict=True), 1) if entry["id"] is None}
            entries = {}
            for number, entry in enumerate(order, 1):
                part = parts.get(entry["id"] or "")
                if part is None or (part["status"] != "blocked" and not entry["fields"]):
                    continue
                waits = range(1, number) if entry["after"] is None else entry["after"]
                note = {"kind": "continued", "files": len(_last(part, "work").get("changed") or []), "before": [item_key(added[n]) for n in waits if n in added]}
                if "assignee" in entry["fields"]:
                    note |= {"from": _last(part, "work").get("agent") or part["assignee"], **({"thread_id": part["home_thread_id"]} if part.get("home_thread_id") else {})}
                entries[part["id"]] = note
            entries[item_id] = {
                "kind": "replanned",
                "run_id": run_id,
                "key": item_key(stuck),
                "reason": (stuck.get("blocked_reason") or "")[:1000],
                "kept": [item_key(parts[entry["id"]]) for entry in order if entry["id"] and (parts[entry["id"]].get("home_thread_id") or _worked_in(parts[entry["id"]]))],
                "dropped": [{"key": item_key(parts[part_id]), "reason": reason} for part_id, reason in dropped.items()],
                "subtasks": _planned(list(added.values())),
            }
            return entries

        return await self.items.revise_plan(item_id, user_id=user_id, order=order, dropped=dropped, history=history)


def _planned(rows: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    return [{"id": c["id"], "key": item_key(c), "title": c["title"], "assignee": c["assignee"]} for c in rows]


def get_work_board_service(app: Any) -> WorkBoardService:
    service = getattr(app.state, "work_board", None)
    if service is None:
        service = WorkBoardService(app)
        app.state.work_board = service
    return service
