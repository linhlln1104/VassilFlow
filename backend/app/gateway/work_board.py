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
What the reviewer or the server still named stays on the finished card, and the
owner can open a new item for it (``app.gateway.work_follow``). That one starts
from the accepted files, and its agents are told what has to keep working.

Every step is an ordinary run of the owner, with the owner's permissions and
the deployment's model policy. Steps run in this process; after a restart the
next board read marks interrupted items blocked, and the user restarts them.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import re
import shutil
import threading
import time
from collections.abc import Awaitable, Callable, Collection, Iterator, Mapping, Sequence
from contextlib import contextmanager, nullcontext
from datetime import datetime
from functools import partial
from pathlib import Path
from typing import Any, NamedTuple

from langchain_core.messages import HumanMessage
from vassilflow_extension_api.agent_runs import AgentRunError

from app.gateway import conversation_delivery
from app.gateway.conversation_delivery import ResultUnavailableError
from app.gateway.conversation_reader import read_visible_message_page
from app.gateway.extension_agent_runs import start_when_free
from app.gateway.project_model_policy import thread_model_policy, thread_policy_projects
from app.gateway.work_checks import CHECKS, SERVER, checks_entry, checks_text, shown_checks, unchecked
from app.gateway.work_follow import FOLLOWED, FOLLOWS, base_state, bases, in_chat, link_view, linked_items
from app.gateway.work_review import (
    ELSEWHERE,
    EXTRA,
    MAX_NOTES,
    REVIEWS,
    TIDY,
    WEIGH_RULES,
    blocking,
    count_tries,
    extra,
    finished,
    lesser,
    parse_review,
    points_text,
    rare,
    remarks,
    review_rules,
    review_text,
    rounds_used,
    small,
    solved,
    standing,
    tidied,
    to_fix,
    to_tidy,
    to_weigh,
    weigh_text,
    weighed,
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
from vassilflow.projects.context import pinned_checks
from vassilflow.runtime import ConflictError
from vassilflow.runtime.runs.verification import is_budget_stop
from vassilflow.sandbox.lease import run_sync_lifecycle_operation
from vassilflow.sandbox.project_checks import check_pages, check_tests, not_run
from vassilflow.sandbox.project_page_tool import page_browser
from vassilflow.sandbox.project_tools import check_image
from vassilflow.sandbox.script_tool import script_image, script_libraries
from vassilflow.sandbox.security import is_host_bash_allowed, uses_local_sandbox_provider
from vassilflow.utils.file_io import await_drained
from vassilflow.utils.messages import get_original_user_content_text
from vassilflow.utils.oneshot_llm import run_oneshot_llm_detailed
from vassilflow.utils.time import now_iso

logger = logging.getLogger(__name__)

THREAD_ROLE_KEY = THREAD_BOARD_ROLE_METADATA_KEY
THREAD_ITEM_KEY = "work_board_item"
# The built-in agent. It always exists, and no custom agent can have this name.
DEFAULT_AGENT = "lead_agent"
# What a blocked item waits for, besides "user" and "subtask".
APPROVAL, ACCEPTANCE = "approval", "acceptance"
# It waits until the items that it builds on are accepted, and then starts by itself.
ITEMS = "items"
# The history entries that answer the owner's notes: plans of a lead, and runs of a worker or the owner taking the work as it is.
_PLANS, _WORKED = ("planned", "replanned"), ("work", "taken")
# How long words for an item wait for its result to be finished.
_FINISHING_SECONDS = 90
_TERMINAL = ("success", "error", "timeout", "interrupted", "waiting_for_input")
_REVIEW_BRIEF = "workspace/.review/brief.md"
_SUBTASKS = re.compile(r"```subtasks\s*\n(.*?)```", re.DOTALL | re.IGNORECASE)
_NEEDS_USER = re.compile(r"```needs_user\s*\n(.*?)```", re.DOTALL | re.IGNORECASE)
_MERGE_UPLOADS = "uploads/merge"
# How much of a later subtask's task the subtask before it sees.
_BUILDS_ON_CHARS = 2000
_WORK_HEADING = "# Work item"
# Paths a prompt lists, so that an agent can open files without searching first.
_MAX_LISTED_FILES = 80
_MAX_LISTED_EXTRAS = 20
# Characters of the owner's later words in one prompt; the newest stay.
_MAX_OWNER_CHARS = 24_000
# The second look at a review's points is one short answer.
_WEIGH_SECONDS = 300
# Messages of the owner that a proposal takes from its chat.
_MAX_CHAT_MESSAGES = 20
# Characters of what earlier items of a chain were asked for; the newest item comes first.
_MAX_EARLIER_CHARS = 12_000
# With less room than this, an older item says nothing useful.
_MIN_EARLIER_CHARS = 300
# Items that a prompt names as unfinished work next to its own.
_MAX_BESIDE = 5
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


def proposal_digest(description: str | None, parts: Sequence[Mapping[str, Any]]) -> str:
    """Tells whether the owner changed a proposal before approving it."""
    text = json.dumps([description or "", *([part["title"], part.get("description") or ""] for part in parts)], ensure_ascii=False)
    return hashlib.sha256(text.encode()).hexdigest()


def _chat_words(row: Mapping[str, Any]) -> str:
    """What the owner wrote in one message of a chat; empty for every other message."""
    message = row.get("content")
    if not isinstance(message, Mapping) or message.get("type") != "human":
        return ""
    extra = message.get("additional_kwargs") or {}
    if extra.get("hide_from_ui") and read_human_input_response(extra) is None:
        return ""
    return get_original_user_content_text(message.get("content"), extra).strip()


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


def _with_note(description: str | None, note: str) -> str:
    return f"{description}\n\n{note}" if description else note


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


class FinishedMeanwhile(ValueError):
    """A plan has notes for agents whose subtasks ended while the lead was planning."""

    def __init__(self, keys: Sequence[str]) -> None:
        self.keys = tuple(keys)
        super().__init__(f"{', '.join(keys)} {'was' if len(keys) == 1 else 'were'} finished in the meantime. Put what you noted for {'it' if len(keys) == 1 else 'them'} into a new subtask")


def parse_replan(
    text: str, members: set[str], limit: int, unfinished: Sequence[Mapping[str, Any]], *, parallel: bool = False, in_place: bool = False, busy: Collection[str] = (), ended: Collection[str] = ()
) -> tuple[list[dict[str, Any]], dict[str, str]]:
    """The lead's new plan: everything still to do in its order, and why the dropped subtasks go, by ID.

    An entry with the ``key`` of an unfinished subtask keeps it with its files
    and can change it; with ``drop`` it is given up. An entry without is a new
    subtask. Unfinished subtasks that the lead does not name stay, after the
    others, except stopped ones: about these the lead has to decide. With
    ``in_place`` they come before the listed ones instead, up to the first that
    followed them, so that a subtask does not run before what it builds on only
    because it was changed.
    The subtasks in ``busy`` were being worked on when the lead was asked. They
    stay as they are and can only get a ``note`` for their agent, unless they are
    in ``ended`` and take no more.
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
    entries = _subtasks_block(text)
    keys = [str(entry.get("key") or "").strip().upper() for entry in entries]
    places_of = {key: place for place, key in enumerate(known)}
    left_out = [key for key in known if key not in keys]
    if late := [key for entry, key in zip(entries, keys, strict=True) if key in known and known[key]["id"] in ended and known[key]["id"] in busy and str(entry.get("note") or "").strip()]:
        raise FinishedMeanwhile(late)
    for index, (entry, key) in enumerate(zip(entries, keys, strict=True), 1):
        # Up to the next listed subtask, or up to the dropped one that a new subtask at the end replaces.
        until = next((places_of[k] for k in keys[index - 1 :] if k in known), max((places_of[k] for k in keys[: index - 1] if k in known and known[k]["id"] in dropped), default=len(known)))
        while in_place and left_out and places_of[left_out[0]] < until:
            order.append({"id": known[left_out[0]]["id"], "fields": {}})
            numbers[left_out.pop(0)] = len(order)
            asked_after.append((0, None))
        if key:
            if key not in known:
                raise ValueError(f"{key} is not an unfinished subtask; these are: {', '.join(known)}. Leave `key` out for a new one")
            if key in listed:
                raise ValueError(f"{key} is listed twice")
            listed.add(key)
            part, note = known[key], str(entry.get("note") or "").strip()[:4000]
            if part["id"] in busy:
                if "drop" in entry or any(value and value != part.get(name) for name, value in _subtask_fields(entry).items()):
                    raise ValueError(f"{key} is being worked on right now, so it stays as it is. Say in `note` what its agent should do as well, or plan a new subtask after it")
                order.append({"id": part["id"], "fields": {}, "busy": True, **({"note": note} if note else {})})
                numbers[index] = numbers[key] = len(order)
                asked_after.append((index, None))
                continue
            if "drop" in entry:
                reason = entry["drop"].strip() if isinstance(entry["drop"], str) else ""
                if not reason:
                    raise ValueError(f"say in `drop` why {key} is given up")
                dropped[known[key]["id"]] = reason[:1000]
                continue
            fields = {name: value for name, value in _subtask_fields(entry).items() if value and value != known[key].get(name)}
            if note:
                fields["description"] = _with_note(fields.get("description") or part.get("description"), note)
            if "assignee" in fields:
                _check_member(index, fields["assignee"], members)
            order.append({"id": known[key]["id"], "fields": fields})
        else:
            order.append({"id": None, "fields": _new_subtask(index, entry, members)})
        numbers[index] = len(order)
        if key:
            numbers[key] = len(order)
        asked_after.append((index, entry.get("after") if parallel else None))
    if undecided := [key for key, part in known.items() if part["status"] == "blocked" and part["id"] not in busy and key not in listed]:
        raise ValueError(f"say what happens to {', '.join(undecided)}: list it with its `key` to keep it and its files, or with `drop` and the reason")
    if (added := sum(entry["id"] is None for entry in order)) > limit:
        raise ValueError(f"at most {limit} new subtasks are allowed, got {added}")
    for key in left_out:
        order.append({"id": known[key]["id"], "fields": {}})
        numbers[key] = len(order)
    for entry in order:
        if entry["id"] in busy:
            entry["busy"] = True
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
        if entry.get("busy"):
            # It has begun, so it waits for nothing any more.
            entry["after"] = []
            continue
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
            elif kind == "feedback" and not entry.get("by_lead"):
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


def chat_section(item: Mapping[str, Any]) -> list[str]:
    """What the owner wrote in the chat that an item came from, word for word.

    The text of a proposal is an agent's, and its next version can leave out
    what the first one held, while the agents of the board never see the chat.
    """
    approved = _last(item, "approved")
    if not approved.get("said"):
        return []
    rule = (
        "The owner changed the task before approving it: where the two differ, the task holds."
        if approved.get("edited")
        else "An agent wrote the task above from them. Where the two differ, or the task leaves something out, these words hold."
    )
    lines = ["## What the owner wrote in the chat this came from", f"Word for word, oldest first. {rule} Leave aside what is about something else.", ""]
    for number, text in enumerate(approved["said"], 1):
        lines += [f"### Message {number}", _quoted(text, _MAX_OWNER_CHARS), ""]
    return lines


def notes_left(item: Mapping[str, Any], *answers: str) -> list[dict[str, Any]]:
    """The owner's notes that no entry of the kinds ``answers`` has had yet, oldest first.

    ``heard`` on a plan or a run of the work counts the notes that its prompt
    had: one that came while it ran is still open. A run that failed, timed out
    or asked something has answered nothing.
    """
    notes: list[dict[str, Any]] = []
    heard = 0
    for entry in item.get("history") or []:
        if entry.get("kind") == "feedback":
            notes.append(entry)
        elif entry.get("kind") in answers and (entry["kind"] != "work" or finished(entry)):
            heard = entry.get("heard", len(notes))
    return notes[heard:]


def _heard(item: Mapping[str, Any]) -> int:
    return sum(1 for entry in item.get("history") or [] if entry.get("kind") == "feedback")


def _words(notes: Sequence[Mapping[str, Any]]) -> str | None:
    return "\n\n".join(("The lead of your team adds, after new words of the owner: " if entry.get("by_lead") else "") + (entry.get("notes") or "") for entry in notes) or None


def owner_section(item: Mapping[str, Any], said: Sequence[Mapping[str, str]]) -> list[str]:
    """The owner's request in their own words, for every agent of the item."""
    kept, size = [], 0
    for word in reversed(said):
        size += len(word["text"])
        if kept and size > _MAX_OWNER_CHARS:
            break
        kept.insert(0, word)
    lines = [f"## What the owner asked for: {item['title']}", item.get("description") or "(no description)", "", *chat_section(item)]
    if kept:
        lines += ["## What the owner said later", "Oldest first. Where two differ, the later one holds.", ""]
        lines += [f"({len(said) - len(kept)} older ones are left out here.)", ""] if len(kept) < len(said) else []
    for word in kept:
        where = f", about {word['about']}" if word["about"] else ""
        lines += [f"### {word['at'][:16].replace('T', ' ')}{where}", *([f"Asked: {word['question']}"] if word["question"] else []), word["text"], ""]
    return lines


def _quoted(text: str, size: int) -> str:
    """Up to ``size`` characters as a quote, so that a heading or an open code block in them ends with it."""
    shown = text if len(text) <= size else text[: max(size, 0)].rstrip()
    lines = "\n".join(f"> {line}".rstrip() for line in shown.splitlines())
    return lines if len(text) <= size else f"{lines}\n\n(The rest is left out.)"


def earlier_text(item: Mapping[str, Any], subtasks: Sequence[Mapping[str, Any]] = (), *, room: int = _MAX_EARLIER_CHARS) -> str:
    """A finished item as its owner asked for it, for the agents that go on from its files, in about ``room`` characters.

    The owner's later words can correct the first ones, so they get their room
    first, the newest before the older. What the owner took as it is stays out:
    those words settle points for the agents of that item, and the same points
    can be the task of the next one.
    """
    first, *rest = ({**source, "history": [entry for entry in source.get("history") or [] if entry.get("kind") != "taken"]} for source in (item, *subtasks))
    said, kept, left = owner_said(first, rest), [], room * 2 // 3
    for word in reversed(said):
        if kept and len(word["text"]) > left:
            break
        about, asked = f", about {word['about']}" if word["about"] else "", f', asked "{" ".join(word["question"].split())}"' if word["question"] else ""
        kept.insert(0, f"The owner said later{about}{asked}:\n{_quoted(word['text'], left)}")
        left -= len(word["text"])
    if len(kept) < len(said):
        kept.insert(0, f"({len(said) - len(kept)} older words of the owner are left out here.)")
    asked_for = _quoted("\n\n".join([item.get("description") or "(no description)", *(_last(item, "approved").get("said") or [])]), room - sum(map(len, kept)))
    return "\n\n".join([f"### {item_key(item)}: {item['title']}\n{asked_for}", *kept])


def earlier_section(earlier: str | None, *, review: bool = False) -> list[str]:
    """What the owner accepted before, with what it means here; nothing for an item that goes on from no other."""
    if not earlier:
        return []
    rule = (
        "When this work breaks something of it, that is a `request` point. What was missing or wrong there before this work is no point, unless the task asks for it."
        if review
        else "It is finished, so do not do it again. Where your task seems to replace a part of it, such as a check, keep both unless the owner says otherwise."
    )
    return ["## Accepted before, and has to keep working", f"The owner accepted the work below, and this item goes on from its files. Where their words differ, the later ones hold. {rule}", "", earlier, ""]


def beside_section(others: Sequence[Mapping[str, Any]]) -> str:
    """The unfinished work next to an item, so that nobody asks the owner for files that the board brings."""
    if not others:
        return ""
    lines = [
        f"- {item_key(other)} {other['title']}: " + ("not approved yet" if other.get("waiting_on") == APPROVAL else "waits for the owner to accept it" if other.get("waiting_on") == ACCEPTANCE else "not finished")
        for other in others[:_MAX_BESIDE]
    ]
    rule = (
        "Other agents do this work, and its result is not in your files. Do not do it again, and do not count its absence as a fault. "
        "The board brings the files here once the owner accepts them, so never ask the owner to hand them over. "
        "If this item cannot go on without that result, say that it has to wait and name the key."
    )
    return "\n".join(["", "", "## Other unfinished work from the same conversation", *lines, "", rule])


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


class _Checks(NamedTuple):
    """How the server runs the code of an item's project: the image, how its program starts if the owner said so, and the browser for its pages."""

    image: str
    entry: str | None
    browser: str | None


def run_limits(*, shell: bool, tests: bool, pages: bool = False, scripts: str | None = None) -> str | None:
    """What the agents of an item cannot execute; None when they have a shell.

    Without it a lead plans "run the tests" and a reviewer sends good work back
    for a run that no agent can do. ``scripts`` says what the image for an
    agent's own Python holds, when the operator named one.
    """
    if shell:
        return None
    if scripts is not None:
        can = [f"`run_python` runs Python offline on a copy of the files and saves the files it makes; its environment: {scripts or 'only the standard library is certain'}"]
        can += ["`run_project_tests` runs the Python tests"] if tests else []
        can += ["`try_project_page` uses the project's pages in a browser, step by step like a person"] if pages else []
        server = " The server runs the tests too after every finished step." if tests else ""
        return f"No agent of this item has a shell. {'. '.join(can)}.{server} Nothing else can be executed, and nothing can be downloaded or installed."
    if pages:
        return (
            "No agent of this item has a shell. `run_project_tests` runs the Python tests, and `try_project_page` uses the project's pages in a browser, step by step like a person. "
            "The server runs the tests and opens the pages too after every finished step, but it does not sign in, fill in or click anything. Nothing else can be executed."
        )
    if tests:
        return "No agent of this item has a shell. `run_project_tests` runs the Python tests, and the server runs them too after every finished step; nothing else can be executed."
    return "No agent of this item can run code or tests: there is no shell and no test runner."


def _run_rule(limits: str) -> str:
    """What a worker without a shell does to check its work.

    With tools for it, "check by reading" alone made an agent leave them unused,
    so the server and the reviewer found what one run would have shown.
    """
    use = ["run the tests with `run_project_tests`"] if "`run_project_tests`" in limits else []
    use += ["use every page you changed with `try_project_page`"] if "`try_project_page`" in limits else []
    use += ["open or run what you made with `run_python`"] if not use and "`run_python`" in limits else []
    if not use:
        return "Do not look for another way to run something: check your work by reading it, and say in your reply what was not run."
    return f"After your last change, {' and '.join(use)}, and fix what they show. Do not look for another way to run something: check the rest by reading it, and say in your reply what was not run."


def _order_rules(limit: int, parallel: int, verb: str, limits: str | None = None, *, new: bool = False) -> list[str]:
    limited = [f"{limits} Do not plan a subtask that needs more than that, and do not make such a run part of what done means. The user runs it."] if limits else []
    many = f"{verb} at most {limit} {'new ' if new else ''}subtasks."
    if parallel <= 1:
        return [f"{many} They run one after another, in your order, each on the files the earlier ones left, and each is reviewed before the next starts.", *limited]
    waits = "In `after`, list the numbers of the earlier subtasks (the first is 1) whose result this one needs or whose files it also edits. `[]` means it can start at once."
    return [
        f"{many} Up to {parallel} of them run at the same time, each on its own copy of the files. Each is reviewed, then its changes are merged.",
        waits + (" The key of an unfinished subtask also works. Without `after` an entry waits for all entries before it." if new else ""),
        "Two subtasks that edit the same file must not run at the same time: order them with `after`, or make them one subtask.",
        *limited,
    ]


def _size_rules(parallel: int) -> list[str]:
    """How far the lead splits the item. Told only to use few subtasks, it left members of a large team idle."""
    if parallel <= 1:
        return [
            "Every subtask costs its own work run and its own review. Use as few as the item needs: one is right for a small item, unless the item asks for more.",
            "Give each subtask to the member whose role fits it.",
        ]
    return [
        "Split by what can be built side by side. When the item holds separate pieces of real size, such as modules, pages, documents or topics with their own files, make each piece its own subtask that can start at once.",
        "When the pieces need common rules, data or code, plan one first subtask for that and let the pieces wait only for it. "
        "Everybody waits for that one, so put in it only what the others call or read. What nobody calls, such as backup and restore, sample data, reports, a page or a guide, is a piece of its own that starts with the others.",
        "Keep in one subtask what edits the same files, and what is only a small change: every subtask costs its own work run and its own review. One subtask is right for a small item, unless the item asks for more.",
        "Give each subtask to a member whose role fits it. Several members can have the same role: give subtasks that run at the same time to different members.",
    ]


def _builds_on(other: Mapping[str, Any], item: Mapping[str, Any]) -> bool:
    """Whether ``other``, a subtask of the same item, starts only on the result of ``item``."""
    if other.get("depends_on") is not None:
        return item["id"] in other["depends_on"]
    return other["position"] > item["position"]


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
    earlier: str | None = None,
) -> str:
    lines = [f"{_WORK_HEADING} {item_key(item)}: {item['title']}", ""]
    if parent is not None:
        lines += [f"This is one subtask of {item_key(parent)}: {parent['title']}.", "Earlier subtasks' results are already in your files. Do only this subtask.", ""]
        lines += owner_section(parent, said)
        if siblings:
            lines += ["## Open subtasks of other agents", *siblings, "Leave their part to them. A test that fails only because their part is missing is theirs too: name it in your reply.", ""]
    lines += earlier_section(earlier)
    if item.get("description"):
        lines += ["## What to do", item["description"], ""]
    if parent is None:
        lines += chat_section(item)
    lines += [
        *([_OWNER_FIRST, ""] if parent is not None else []),
        *_files_section(files),
        "Your files are under /mnt/user-data/workspace and /mnt/user-data/outputs. Change project files where they are; the host takes over every change, so do not copy them to outputs.",
        *([f"{limits} {_run_rule(limits)}"] if limits else []),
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
    if feedback and round_no:
        lines += ["A point names the place where a fault was seen. Find its cause, look for the same fault in the rest of your work, and fix it everywhere: a place you leave comes back as the next round."]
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


_WHOLE_REVIEW = (
    "Several agents did this item, one subtask each, and every review so far looked at one subtask only. So check what nobody has checked yet. "
    "Go through the owner's words one by one and find each wish in the files: the lead can have given one to nobody. "
    "Then follow the program across the subtasks, wherever one calls, stores or shows what another one made."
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
    whole: bool = False,
    accepted: str | None = None,
    later: bool = True,
    waited_for: bool = False,
) -> str:
    changed = changed or []
    listed = [f"- /mnt/user-data/{rel}" for rel in changed[:_MAX_LISTED_FILES]] + ([f"- and {len(changed) - _MAX_LISTED_FILES} more, named in the brief"] if len(changed) > _MAX_LISTED_FILES else [])
    return "\n".join(
        [
            f"You review work item {item_key(item)}: {item['title']}.",
            *([f"It is one subtask of {item_key(parent)}: {parent['title']}. Judge this subtask only."] if parent else []),
            *([_WHOLE_REVIEW] if whole else []),
            "",
            *(["## Open subtasks of other agents", *siblings, ""] if siblings else []),
            "The worker's files are copied under /mnt/user-data/workspace and /mnt/user-data/outputs. You cannot change them.",
            "Read /mnt/user-data/" + _REVIEW_BRIEF + ": the task, the worker's reply, the host's own checks, and every changed file with its diff since the item started.",
            "The diff of a new file is the whole file, unless the brief says that it was cut. Open a changed file when its diff does not show enough, and open it in the same turn as the brief when you expect to need it.",
            *(["The changed files that exist now:", *listed] if listed else []),
            "",
            *review_rules(subtask=parent is not None, siblings=bool(siblings), earlier=earlier, limits=limits, rare=later, waited_for=waited_for),
            "",
            *owner_section(parent or item, said),
            *earlier_section(accepted, review=True),
        ]
    ).rstrip()


def _roster(members: list[Mapping[str, str]]) -> list[str]:
    return [f"- `{m['agent']}`" + (f": {m['role']}" if m.get("role") else "") for m in members]


def lead_prompt(
    item: Mapping[str, Any], team: Mapping[str, Any], members: list[Mapping[str, str]], limit: int, parallel: int = 1, files: list[str] | None = None, *, limits: str | None = None, asked: str | None = None, earlier: str | None = None
) -> str:
    return "\n".join(
        [
            f"You lead the team {team['name']}. Plan work item {item_key(item)}: {item['title']}.",
            "",
            item.get("description") or "",
            "",
            *chat_section(item),
            *(["## What the owner of the item adds", asked, ""] if asked else []),
            *earlier_section(earlier),
            "Every member and every reviewer gets this request in full, next to the description that you write.",
            "",
            "Team members:",
            *_roster(members),
            "",
            *_files_section(files),
            "Your files are under /mnt/user-data/workspace and /mnt/user-data/outputs; read what you need to plan, but do not do the work yourself.",
            *_order_rules(limit, parallel, "Split the item into", limits),
            *_size_rules(parallel),
            "Give each subtask a description that says what done means. Together the subtasks cover everything the request asks for.",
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
    earlier: str | None = None,
) -> str:
    """Asks the lead for subtasks that fix what the review of the combined result found, or what the owner asks for."""
    return "\n".join(
        [
            f"You lead the team {team['name']}. Every subtask of work item {item_key(item)} is finished and merged into your files, but {'the owner of the item' if asked else 'the reviewer'} asks for changes in the combined result.",
            "",
            *owner_section(item, said),
            *earlier_section(earlier),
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
    earlier: str | None = None,
) -> str:
    """Asks the lead what to change so that the unfinished subtasks can go on.

    ``question`` is what the lead asked the user last time; the user has started
    the item again since.
    """
    stopped = [blocked, *(s for s in subtasks if s["status"] == "blocked" and s["id"] != blocked["id"])]
    done = [f"- {item_key(s)} {s['title']}" for s in subtasks if s["status"] == "done"]
    waiting = [_about(s) for s in subtasks if s["status"] not in ("done", "cancelled", "blocked") and s["id"] != blocked["id"]]
    keys = ", ".join(item_key(s) for s in stopped)
    return "\n".join(
        [
            f"You lead the team {team['name']}. Subtask {item_key(blocked)} of work item {item_key(item)} could not be finished. Change the plan so that the rest of the item can go on.",
            "",
            *([f"You asked the user: {question}", "They have started the item again. Their answer is " + ("below." if asked else "in this conversation or in the item's description below."), ""] if question else []),
            *(["## What the owner of the item says", asked, ""] if asked else []),
            *owner_section(item, said),
            *earlier_section(earlier),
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


def addition_prompt(
    item: Mapping[str, Any],
    team: Mapping[str, Any],
    members: list[Mapping[str, str]],
    limit: int,
    parallel: int,
    *,
    subtasks: list[Mapping[str, Any]],
    asked: str,
    limits: str | None = None,
    said: Sequence[Mapping[str, str]] = (),
    earlier: str | None = None,
    busy: Collection[str] = (),
) -> str:
    """Asks the lead to fit in what the owner said while subtasks are still open; those in ``busy`` run meanwhile."""
    done = [f"- {item_key(s)} {s['title']}" for s in subtasks if s["status"] == "done" and s["id"] not in busy]
    waiting = [s for s in subtasks if s["status"] not in ("done", "cancelled") and s["id"] not in busy]
    working = [s for s in subtasks if s["id"] in busy]

    def listed(parts: Sequence[Mapping[str, Any]]) -> list[str]:
        return [_about(s) for s in parts] or ["(none)"]

    return "\n".join(
        [
            f"You lead the team {team['name']}. The owner of work item {item_key(item)} has said something while the work goes on. Change the plan of the unfinished subtasks so that it covers this too.",
            "",
            "## What the owner of the item says now",
            asked,
            "",
            *owner_section(item, said),
            *earlier_section(earlier),
            "## Finished subtasks, merged into your files",
            *(done or ["(none)"]),
            "",
            *(["## Subtasks that agents work on right now", *listed(working), ""] if working else []),
            "## Subtasks that have not started" if working else "## Unfinished subtasks",
            *listed(waiting),
            "",
            "Team members:",
            *_roster(members),
            "",
            "Change only what the owner's words touch:",
            '- `{"key": "VF-1"}` keeps an unfinished subtask. Add `description`, `title` or `assignee` to change it; a new description replaces the old one as a whole, so keep in it what still holds.',
            "- An entry without `key` is a new subtask. Use it for what belongs to no unfinished subtask, also when it changes something that is finished, and put it before the subtasks that need it.",
            '- `{"key": "VF-1", "drop": "why"}` gives a subtask up. Do this only when the owner no longer wants it.',
            *(
                [
                    f'- `{{"key": "{item_key(working[0])}", "note": "..."}}` tells the agent of a subtask that is worked on right now what the owner\'s words change for it. '
                    "It reads the note when its current run ends, before the review. Such a subtask cannot be changed, moved to another member or dropped. "
                    "A change to what it makes goes into the note as a whole. Only a piece of its own, with its own files, is a new subtask. Give no wish to both."
                ]
                if working
                else []
            ),
            "Unfinished subtasks that you leave out stay as they are and in their place: they run before your entries, except those that came after a subtask in your list.",
            "The finished ones stay. When nothing has to change, list one unfinished subtask with only its `key`.",
            *(
                [
                    "When the owner wants it faster or with more agents, make more of the open work run side by side: split a large subtask that has not started into pieces with their own files, for different members, "
                    "and give a subtask that waits without need a shorter `after`. Do not add work that the item does not need."
                ]
                if parallel > 1
                else []
            ),
            *(["No other subtask starts until your plan is there."] if working else []),
            "Your files hold the finished work. Read what you need to plan, but do not do the work yourself.",
            *_order_rules(limit, parallel, "Give", limits, new=True),
            "",
            "End your reply with the new plan, exactly in this form:",
            *_plan_form(parallel, keep=item_key(waiting[0]) if waiting else None),
        ]
    )


_LEFT = "Raise one again as `later` when it still holds, without a number. Leave out what is solved."
_NOTED = "Raise one again as a `note` when it still holds, without a number. Leave out what is solved, and write one point for one fault, also when several below name it."
_EXTRAS = "They show only after a step that nobody spoke of. The owner decides about them, so do not raise one again, in any kind and in no other words."


def review_brief(
    item: Mapping[str, Any],
    *,
    worker_reply: str,
    view: RunView,
    seed_dir: Path,
    user_data: Path,
    refused: list[str] | None = None,
    earlier: Sequence[Mapping[str, Any]] = (),
    noted: Sequence[Mapping[str, Any]] = (),
    checks: Mapping[str, Any] | None = None,
) -> str:
    return "\n".join(
        [
            f"# Review brief: {item_key(item)} {item['title']}",
            "",
            "## Task",
            item.get("description") or item["title"],
            "",
            *(["## What the last review asked for", points_text(earlier), ""] if earlier else []),
            *(["## Rare faults that the last review left", _LEFT, "", points_text(rare(noted)), ""] if rare(noted) else []),
            *(["## Small points the last review noted", _NOTED, "", points_text(small(noted)), ""] if small(noted) else []),
            *(["## Faults that are left to the owner", _EXTRAS, "", points_text(extra(noted)), ""] if extra(noted) else []),
            "## The worker's final reply",
            worker_reply.strip() or "(no reply)",
            "",
            *(["## Tools the worker could not use", f"Nobody was there to approve: {', '.join(refused)}.", ""] if refused else []),
            *(["## The server's own check", checks_text(checks), ""] if checks else []),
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
    return (last.get("stop") or {}).get("code") == "checks" or (before.get("kind") in ("review", CHECKS) and before.get("decision") == "CHANGES")


def _last(item: Mapping[str, Any], *kinds: str) -> dict[str, Any]:
    return next((h for h in reversed(item.get("history") or []) if h.get("kind") in kinds), {})


def _worked_in(item: Mapping[str, Any]) -> str | None:
    """The thread that holds the files of a started subtask, also after it went to another agent that has not begun."""
    return next((h["thread_id"] for h in reversed(item.get("history") or []) if h.get("kind") in ("work", "continued") and h.get("thread_id")), None)


def _tests_run(verification: Mapping[str, Any] | None) -> str | None:
    """How the last tests of a run ended, when it changed nothing after them."""
    return ((verification or {}).get("tests") or {}).get("after_last_write")


def _ran_tests(item: Mapping[str, Any]) -> str | None:
    """How tests ended in the last work run of an agent, a review after it or the server's own run; None when none ran on the files as they are."""
    for entry in reversed(item.get("history") or []):
        if entry.get("tests"):
            return entry["tests"]
        if entry.get("kind") == "work":
            break
    return None


def _tidy_note(points: Sequence[Mapping[str, Any]]) -> str:
    return (
        "Your work is approved. The faults below were left for this one round, because they show only when things meet in time, or because they are in a guide. "
        "Fix each of them now and change nothing else. Keep how other files call yours, and the data that they read. "
        f"Leave a fault that cannot be fixed that way, and say so in your reply.\n{points_text(rare(points))}"
    )


def _about(part: Mapping[str, Any]) -> str:
    """An unfinished subtask in one line for the lead."""
    merged = " Its work is approved and merged; only rare faults in it are still being fixed." if tidied(part.get("history")) else ""
    return f"- {item_key(part)} {part['title']} (`{part['assignee']}`): {part.get('description') or 'no description'}{merged}"


def _open_clash(item: Mapping[str, Any]) -> bool:
    """Whether the files moved in a clash and no run has put the subtask's own change back since."""
    return next((h.get("kind") == "merge_conflict" for h in reversed(item.get("history") or []) if h.get("kind") == "merge_conflict" or finished(h)), False)


def _unmerged(item: Mapping[str, Any], subtasks: Sequence[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    """Subtasks that are done but not merged: the owner took them, or the Gateway stopped between the approval and the merge."""
    merged: set[str] = set()
    for entry in item.get("history") or []:
        if entry.get("kind") == "merged":
            merged.add(entry.get("subtask"))
        elif entry.get("kind") == TIDY:
            # They worked on after their merge.
            merged.difference_update(entry.get("subtasks") or [])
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
        # Running items and subtasks that take no more words, because their result is being finished.
        self._closing: set[str] = set()
        self._telling = asyncio.Lock()
        # Wakes the team item that the owner has just said something about.
        self._spoken: dict[str, asyncio.Event] = {}
        # Names of threads that have not run yet.
        self._titles: dict[str, str] = {}
        # Runs that a stop cancelled, whose sessions still hold all their steps.
        self._cut_off: list[tuple[Any, str, str]] = []
        self._cleaning: set[asyncio.Task[None]] = set()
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

    async def start(self, runs: Any, *, user_id: str, item_id: str, notes: str | None = None, acceptance: bool | None = None, after: Sequence[str] | None = None, by_itself: bool = False) -> dict[str, Any]:
        """Start an item, approve a proposed one, or send one back with the owner's ``notes``.

        ``acceptance`` is stored with the start, so an approval never runs under the older choice.
        While an item that it builds on is unfinished it only waits, and starts ``by_itself``
        when the last of them is accepted. ``after`` holds the owner's choice of these items;
        an empty one runs it now.
        """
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
            if waits == APPROVAL and item["assignee_kind"] != "team" and children and all(c["status"] == "cancelled" for c in children):
                raise BoardError(409, "Every part of this proposal was removed; keep at least one")
            await self._check_assignee(user_id, item, children)
            chosen: dict[str, Any] = {} if acceptance is None else {"acceptance": acceptance}
            if after is not None:
                await self._check_after(user_id, item, after)
                chosen["depends_on"] = list(dict.fromkeys(after))
            if notes is not None:
                await self._add_notes(user_id, item, children, notes)
            ran = item["status"] == "blocked" and (waits != ITEMS or bool(item.get("home_thread_id")))
            entry = {"kind": "approved", **await self._from_chat(user_id, item, children)} if waits == APPROVAL else {"kind": "started", "resume": ran, **({"by_itself": True} if by_itself else {})}
            if unfinished := await self._unfinished_bases(user_id, {**item, **chosen}):
                if waits == ITEMS and after is None:
                    return item
                if waits == APPROVAL:
                    await self._set(user_id, item_id, entry)
                    entry = {"kind": "started", "resume": False, "by_itself": True}
                item = await self._set(user_id, item_id, {"kind": "waits", "items": [{"id": b["id"], "key": item_key(b)} for b in unfinished]}, status="blocked", phase=None, waiting_on=ITEMS, blocked_reason=None, **chosen)
                # One that was accepted in the meantime did not see this item wait yet.
                if await self._unfinished_bases(user_id, item):
                    return item
            item = await self._set(user_id, item_id, entry, status="in_progress", phase="queued", waiting_on=None, blocked_reason=None, **chosen)
            task = asyncio.create_task(self._drive(runs, user_id, item_id), name=f"work-board:{item_id}")
            self._tasks[item_id] = task
            task.add_done_callback(lambda _: self._ended_task(item_id))
            return item
        finally:
            self._starting.discard(item_id)

    async def _bases(self, user_id: str, item: Mapping[str, Any]) -> dict[str, dict[str, Any] | None]:
        """The items that this one builds on, by ID; None for a deleted one."""
        ids = bases(item)
        rows = {row["id"]: row for row in await self.items.get_many(ids, user_id=user_id)}
        return {base: rows.get(base) for base in ids}

    async def _unfinished_bases(self, user_id: str, item: Mapping[str, Any]) -> list[dict[str, Any]]:
        return [base for base in (await self._bases(user_id, item)).values() if base is not None and base_state(base) == "open"]

    async def unfinished_bases(self, user_id: str, item: Mapping[str, Any]) -> list[str]:
        """The keys of the unfinished items that this one builds on."""
        return [item_key(base) for base in await self._unfinished_bases(user_id, item)]

    async def waits(self, user_id: str, item: Mapping[str, Any]) -> bool:
        """Whether an item needs nothing from its owner, because it starts when others are accepted."""
        return item["status"] == "blocked" and item.get("waiting_on") == ITEMS and bool(await self._unfinished_bases(user_id, item))

    async def could_wait_for(self, user_id: str, item: Mapping[str, Any]) -> list[dict[str, Any]]:
        """The approved, unfinished items of the same chat that this one could wait for."""
        if item.get("parent_id") is not None or not item.get("source_thread_id") or self.is_running(item["id"]):
            return []
        if item["status"] not in ("backlog", "todo", "blocked") or item.get("waiting_on") in (ACCEPTANCE, ITEMS):
            return []
        others = [other for other in await self._beside(user_id, item) if other.get("waiting_on") != APPROVAL and other["id"] not in bases(item)]
        return [other for other in others if not await self.builds_on(user_id, other["id"], item["id"])]

    async def _beside(self, user_id: str, item: Mapping[str, Any]) -> list[dict[str, Any]]:
        """The unfinished items of the chat that ``item`` came from, without itself."""
        if not item.get("source_thread_id"):
            return []
        rows = await self.items.list(user_id=user_id, source_thread_id=item["source_thread_id"], top_level=True)
        return [row for row in rows if row["id"] != item["id"] and row["status"] not in ("done", "cancelled")]

    async def builds_on(self, user_id: str, item_id: str, other_id: str) -> bool:
        """Whether an item waits for another one, directly or through others."""
        look, seen = [item_id], set()
        while look:
            if other_id in look:
                return True
            seen.update(look)
            look = [base for row in await self.items.get_many(look, user_id=user_id) for base in bases(row) if base not in seen]
        return False

    async def _check_after(self, user_id: str, item: Mapping[str, Any], after: Sequence[str]) -> None:
        """An item can wait only for work whose files come to its own chat, and never in a circle."""
        rows = {row["id"]: row for row in await self.items.get_many(after, user_id=user_id)}
        for other in after:
            row = rows.get(other)
            if row is None or row["parent_id"] is not None or not item.get("source_thread_id") or row.get("source_thread_id") != item["source_thread_id"]:
                raise BoardError(409, "An item can wait only for other items of the same conversation")
            if await self.builds_on(user_id, other, item["id"]):
                raise BoardError(409, f"{item_key(row)} already waits for {item_key(item)}")

    async def settle(self, request: Any, *, user_id: str, item_id: str, runs: Any = None) -> None:
        """Start the items that waited for this closed one, or stop them when its files never come.

        The owner's own decision about the closed item is what starts them, under
        the same authority. Nothing here undoes that decision when it fails.
        """
        for item in await self.items.list(user_id=user_id, statuses=("blocked",), top_level=True):
            if item.get("waiting_on") != ITEMS or item_id not in bases(item):
                continue
            try:
                found = await self._bases(user_id, item)
                states = {base: base_state(row) for base, row in found.items()}
                if gone := [base for base, state in states.items() if state == "gone"]:
                    keys = {named["id"]: named["key"] for entry in item.get("history") or [] if entry.get("kind") == "waits" for named in entry.get("items") or []}
                    names = [item_key(found[base]) if found[base] else keys.get(base, "a deleted item") for base in gone]
                    await self._stop_waiting(user_id, item, f"This work was to go on from {', '.join(names)}, whose result does not come.", stop={"code": "base_gone", "keys": names})
                elif "open" not in states.values():
                    host = getattr(self._app.state, "agent_runs_host", None)
                    if (runs := runs or (host.bind(request) if host is not None and request is not None else None)) is None:
                        raise BoardError(403, "Everything that this item waited for is accepted. Start it from a signed-in browser session")
                    await self.start(runs, user_id=user_id, item_id=item["id"], by_itself=True)
            except BoardError as exc:
                # Another start was faster, or the item cannot run: then its owner reads why.
                if not self.is_running(item["id"]):
                    await self._stop_waiting(user_id, item, exc.detail)
            except Exception:
                logger.exception("Work board item %s could not go on after %s was closed", item["id"], item_id)

    async def _stop_waiting(self, user_id: str, item: Mapping[str, Any], reason: str, *, stop: dict[str, Any] | None = None) -> None:
        try:
            await self.items.append_history(item["id"], user_id=user_id, entry={"kind": "blocked", "reason": reason, **({"stop": stop} if stop else {})}, expected_waiting=ITEMS, waiting_on="user", blocked_reason=reason)
        except ValueError:
            pass  # Its owner decided something else in the meantime.

    def _ended_task(self, item_id: str) -> None:
        self._tasks.pop(item_id, None)
        self._closing.discard(item_id)
        self._spoken.pop(item_id, None)

    async def tell(self, runs: Any, *, user_id: str, item_id: str, notes: str, said: str | None = None) -> tuple[dict[str, Any], str]:
        """Give what the owner says in the chat to an item, whatever it does now.

        A running item goes on with it. The lead of a team reads it at once, while
        its subtasks run; one agent reads it when its current run ends. A result
        goes back with it and a stopped item goes on with it, as with the notes
        on its card. ``said`` holds the owner's words alone, when ``notes`` adds to
        them. Returns the item and which of these happened.
        """
        await self.sweep()
        for _ in range(2):
            async with self._telling:
                item = await self._own(user_id, item_id)
                if item["parent_id"] is not None:
                    raise BoardError(409, "Tell the whole item, not one of its subtasks")
                if item["status"] in ("done", "cancelled"):
                    raise BoardError(409, f"{item_key(item)} is closed")
                waits = item.get("waiting_on") if item["status"] == "blocked" else None
                if waits == APPROVAL:
                    raise BoardError(409, f"{item_key(item)} still waits for the owner's approval")
                running, task = self.is_running(item_id), self._tasks.get(item_id)
                if (running and item_id not in self._closing) or (not running and (item["status"] in ("backlog", "todo") or waits == ITEMS)):
                    left = notes_left(item, *(_PLANS if await self.items.list(user_id=user_id, parent_id=item_id) else _WORKED))
                    if not any(entry.get("notes") == notes for entry in left):
                        item = await self._set(user_id, item_id, {"kind": "feedback", "notes": notes, "live": True, **({"said": said} if said else {})})
                        if (spoken := self._spoken.get(item_id)) is not None:
                            spoken.set()
                    return item, "running" if running else "waits" if waits == ITEMS else "not_started"
            if not running:
                return await self.start(runs, user_id=user_id, item_id=item_id, notes=notes), "sent_back" if waits == ACCEPTANCE else "resumed"
            if task is not None:
                # The result is being finished. The words are for this result then.
                await asyncio.wait({task}, timeout=_FINISHING_SECONDS)
        raise BoardError(409, f"The result of {item_key(item)} is being finished right now; try again in a minute")

    async def _more(self, user_id: str, item_id: str, *answers: str) -> bool:
        """Whether the owner, or for a subtask the lead, said something that nobody has worked on yet. If not, this run takes no more words."""
        async with self._telling:
            item = await self._own(user_id, item_id)
            if notes_left(item, *answers):
                return True
            self._closing.add(item_id)
            return False

    async def _from_chat(self, user_id: str, item: Mapping[str, Any], children: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
        """The owner's messages that led to a proposal, read when they approve it: only then is the run that proposed it stored for sure.

        Messages before an earlier item of the same chat were about that item.
        """
        proposed, source, state = _last(item, "proposed"), item.get("source_thread_id"), self._app.state
        if not proposed.get("at") or not source or not await state.thread_store.check_access(source, user_id, require_existing=True):
            return {}

        def when(value: str) -> datetime:
            return datetime.fromisoformat(value.replace("Z", "+00:00"))

        others = await self.items.list(user_id=user_id, source_thread_id=source, top_level=True)
        starts = [when(first["at"]) for other in others if other["number"] < item["number"] and _last(other, "approved") and (first := _last(other, "proposed"))]
        until, since = when(proposed["at"]), max(starts, default=None)

        def wanted(row: dict[str, Any]) -> bool:
            at = when(row["created_at"])
            return at <= until and (since is None or at > since) and bool(_chat_words(row))

        rows, _ = await read_visible_message_page(event_store=state.run_event_store, run_manager=state.run_manager, thread_id=source, user_id=user_id, limit=_MAX_CHAT_MESSAGES, message_filter=wanted)
        said, size = [], 0
        for text in map(_chat_words, reversed(rows)):
            size += len(text)
            if said and size > _MAX_OWNER_CHARS:
                break
            said.insert(0, text)
        if not said:
            return {}
        edited = proposed.get("digest") != proposal_digest(item.get("description"), [c for c in children if c["status"] != "cancelled"])
        return {"said": said, **({"edited": True} if edited else {})}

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
            # A cancelled run may first have to finish a step, and nobody has to wait for that.
            cut_off, self._cut_off = self._cut_off, []
            for run in cut_off:
                cleaning = asyncio.create_task(self._drop_steps(*run))
                self._cleaning.add(cleaning)
                cleaning.add_done_callback(self._cleaning.discard)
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
            stranded = item.get("waiting_on") == "user" and (_last(item, "blocked").get("stop") or {}).get("code") == "base_gone"
            if item["status"] != "blocked" or not (stranded or item.get("waiting_on") in (APPROVAL, ACCEPTANCE, ITEMS)):
                raise BoardError(409, "This item has no proposal or result to drop")
            item = await self._set(user_id, item_id, {"kind": "declined", "what": item["waiting_on"]}, status="cancelled", waiting_on=None, blocked_reason=None)
        await self.settle(None, user_id=user_id, item_id=item_id)
        return item

    async def check(self, *, user_id: str, item_id: str) -> dict[str, Any]:
        """Run the project's tests on a result now, because its owner asks for it. Only the card changes."""
        with self._decision(item_id):
            item = await self._own(user_id, item_id)
            if item["status"] != "blocked" or item.get("waiting_on") != ACCEPTANCE or not item.get("home_thread_id"):
                raise BoardError(409, "This item has no result to check")
            seed, home = self._board_dir(user_id, item_id) / "seed", self._user_data(user_id, item["home_thread_id"])
            changed = await asyncio.to_thread(evidence.changed_files, seed, home)
            checked = await self._check(user_id, item, seed=seed, home=home, changed=changed, by_owner=True)
            if checked is None:
                raise BoardError(409, "Give the item a project whose settings run its results")
            return checked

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
            entry = {"kind": "taken", "points": standing(part.get("history")) + (standing(part.get("history"), CHECKS) if _last(part, "review", CHECKS).get("kind") == CHECKS else [])}
            await self._set(user_id, item_id, entry, status="done", phase=None, waiting_on=None, blocked_reason=None)
            if waiting := await self.items.list(user_id=user_id, parent_id=parent["id"], statuses=("blocked",)):
                # A question of the lead stays on the card until it is answered.
                if self._open_question(parent, waiting)[0] is None:
                    await self._block(user_id, parent["id"], _subtasks_blocked([(c, c.get("blocked_reason") or "") for c in waiting]))
                return await self._own(user_id, parent["id"])
        return await self.start(runs, user_id=user_id, item_id=parent["id"])

    async def linked(self, user_id: str, items: Sequence[Mapping[str, Any]]) -> dict[str, dict[str, Any]]:
        """``items`` with those that they go on with and those that go on with them; deleted ones are missing."""
        known = {item["id"]: dict(item) for item in items}
        others = {other for item in items for other in linked_items(item)} - known.keys()
        return known | {row["id"]: row for row in await self.items.get_many(others, user_id=user_id)}

    async def follow(self, *, user_id: str, item_id: str, points: Sequence[str], **fields: Any) -> dict[str, Any]:
        """Open the item in which work goes on from a finished one, for the ``points`` that its owner picked.

        It starts from the chat that has the accepted files, and brings its own
        result there. Files that never came to a chat are copied from the
        finished item's session. It stays in the finished item's project,
        because its prompts quote that item and are under the same data policy.
        A project that is archived or deleted takes no new work.
        """
        with self._decision(item_id):
            item = await self._own(user_id, item_id)
            if item.get("parent_id") is not None or item["status"] != "done":
                raise BoardError(409, "Only a finished item can be followed up")
            picked = list(dict.fromkeys(points))
            free = {point["id"] for point in link_view(item, await self.linked(user_id, [item]))["left"] if point["given_to"] is None}
            if not free.issuperset(picked):
                raise BoardError(409, "Some of these points already have an item of their own, or are gone; read the card again")
            if project_id := item.get("project_id"):
                project = await self._app.state.project_repo.get(project_id, user_id=user_id)
                if project is None:
                    raise BoardError(409, f"The project of {item_key(item)} was deleted, so nothing can go on from it")
                if project.get("status") != "active":
                    raise BoardError(409, f"The project of {item_key(item)} is archived; restore it first")
            chat = item["source_thread_id"] if in_chat(item) and await self._app.state.thread_store.check_access(item["source_thread_id"], user_id, require_existing=True) else None
            link = {"at": now_iso(), "kind": FOLLOWS, "item": item_id, "key": item_key(item), "points": picked}
            if not chat and item.get("home_thread_id"):
                link["from_session"] = True

            def note(created: Mapping[str, Any]) -> dict[str, Any]:
                return {"kind": FOLLOWED, "item": created["id"], "key": item_key(created), "points": picked}

            # One write for both items: half a link would offer the same points again.
            return await await_drained(self.items.create(user_id=user_id, **{**fields, "project_id": project_id}, source_thread_id=chat, history=[link], noted_on=item_id, note=note))

    async def accept(self, request: Any, *, user_id: str, item_id: str, keep_both: bool = False) -> dict[str, Any]:
        """Take the result: the item is done and its files go into the conversation it came from.

        Raises ``DeliveryConflictError`` when the owner changed the same files
        there. With ``keep_both`` those files go into a folder of their own.
        """
        with self._decision(item_id):
            # Once begun it runs to its end or undoes itself, whatever happens to the caller.
            item = await await_drained(self._accept(request, user_id, item_id, keep_both=keep_both))
        await self.settle(request, user_id=user_id, item_id=item_id)
        return item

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
        await self.settle(None, user_id=user_id, item_id=item_id)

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
    async def _cancel_run(runs: Any, thread_id: str, starting: asyncio.Future[Any]) -> str | None:
        """Stop the run of a stopped item, also one that was still being admitted; returns its ID."""
        try:
            run = await starting
        except AgentRunError:
            return None
        try:
            await runs.cancel(thread_id=thread_id, run_id=run.run_id)
        except AgentRunError:
            logger.warning("Could not cancel the work board run on thread %s", thread_id)
        return run.run_id

    async def _drop_steps(self, runs: Any, thread_id: str, run_id: str) -> None:
        """Keep only the states between the runs of an agent's session.

        A run stores the whole session again at each step, and nothing reads
        those states when it is over. Whatever goes wrong here is tried again
        after the session's next run, and never counts against the work.
        """
        from app.gateway.checkpoint_retention import enforce_run_boundary_retention
        from app.gateway.services import reserve_checkpoint_write
        from vassilflow.runtime.runs.worker import _checkpoint_thread_lock

        if self.settings().keep_session_steps or getattr(self._app.state, "checkpoint_channel_mode", "full") != "full":
            return
        try:
            await runs.settle(thread_id=thread_id, run_id=run_id)
            async with runs.host_request("runs:create", thread_id) as request, reserve_checkpoint_write(request, thread_id, user_id=str(request.state.user.id)):
                await enforce_run_boundary_retention(self._app.state.checkpointer, thread_id, thread_lock=_checkpoint_thread_lock(thread_id))
        except Exception:
            logger.warning("Could not drop the finished steps of the work board session %s", thread_id, exc_info=True)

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
            ended: tuple[str, str | None] | None = None
            while ended is None:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    await runs.cancel_and_drain(thread_id=thread_id, run_id=run.run_id)
                    ended = "timeout", None
                    break
                try:
                    current = await runs.wait(thread_id=thread_id, run_id=run.run_id, timeout=min(remaining, 600))
                except TimeoutError:
                    continue
                if current.status in _TERMINAL:
                    ended = current.status, current.stop_reason
        except asyncio.CancelledError:
            if starting is not None and (run_id := await self._cancel_run(runs, thread_id, starting)):
                self._cut_off.append((runs, thread_id, run_id))
            raise
        await self._drop_steps(runs, thread_id, run.run_id)
        return *ended, run.run_id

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

    async def _refresh(self, user_id: str, item: Mapping[str, Any], *, seed: Path, home: Path, source: Path | None) -> None:
        """Bring what came to the chat since an item copied its files into a session that starts again.

        Always when its agents have changed nothing yet, and after a wait also
        next to their changes: that is what the item waited for.
        """
        if source is None or not item.get("home_thread_id") or not home.is_dir():
            return
        changed = await asyncio.to_thread(evidence.changed_files, seed, home)
        since = next((entry["kind"] for entry in reversed(item.get("history") or []) if entry.get("kind") in ("waits", "work", "merged")), None)
        if changed and since != "waits":
            return
        if changed and item["assignee_kind"] == "team" or changed and await self.items.list(user_id=user_id, parent_id=item["id"]):
            ahead = await asyncio.to_thread(evidence.changed_files, seed, source)
            if await asyncio.to_thread(evidence.merge_conflicts, changed, ahead, home, source):
                # No worker holds the files of the whole item. The owner decides about these files when they accept.
                return
        await self._catch_up(user_id, item, seed=seed, home=home, parent_home=source)

    async def _source(self, user_id: str, item: Mapping[str, Any]) -> tuple[Path | None, str | None]:
        """The files that an item starts from, and their thread: its chat, or the session of the finished item that it goes on with.

        That session also stands in for a chat that was deleted before the start.
        """
        source, link, thread_store = item.get("source_thread_id"), _last(item, FOLLOWS), self._app.state.thread_store
        # Once copied, the files no longer depend on the earlier item.
        if link and not item.get("home_thread_id") and not (source and await thread_store.check_access(source, user_id, require_existing=True)):
            earlier = await self.items.get(link["item"], user_id=user_id)
            if earlier is None and (source or link.get("from_session")):
                raise _Blocked(f"This work starts from the files of {link['key']}, and that item was deleted.")
            if session := (earlier or {}).get("home_thread_id"):
                if earlier["status"] not in ("done", "cancelled"):
                    raise _Blocked(f"This work starts from the files of {link['key']}, and that item is open again. Finish it first.")
                source = session
        if not source:
            return None, None
        if not await thread_store.check_access(source, user_id, require_existing=True):
            raise _Blocked("The source thread is gone or not yours.")
        return self._user_data(user_id, source), source

    async def _earlier(self, user_id: str, item: Mapping[str, Any]) -> str | None:
        """What the finished items behind this one were asked for, the latest first; None when it goes on from none.

        An item that it only builds on counts once it is done, and only within
        the same project, whose data policy covers both.
        """
        texts, room, seen, look = [], _MAX_EARLIER_CHARS, {item["id"]}, [item]
        while look:
            behind = look.pop(0)
            if behind is not item:
                texts.append(earlier_text(behind, await self.items.list(user_id=user_id, parent_id=behind["id"]), room=room))
                room -= len(texts[-1])
            link = _last(behind, FOLLOWS)
            found = [row] if link and (row := await self.items.get(link["item"], user_id=user_id)) else []
            found += sorted((row for row in (await self._bases(user_id, behind)).values() if row and row["status"] == "done" and row.get("project_id") == item.get("project_id")), key=lambda row: -row["number"])
            for row in found:
                if row["id"] not in seen:
                    seen.add(row["id"])
                    look.append(row)
            if not look:
                break
            if room < _MIN_EARLIER_CHARS:
                texts.append("(What was accepted before that is left out here.)")
                break
        return "\n\n".join(texts) or None

    async def _run_agent_item(self, runs: Any, user_id: str, item: dict[str, Any], *, parent: dict[str, Any] | None, files: asyncio.Lock | None = None) -> None:
        """Work and review rounds until the item is done; raises _Blocked otherwise.

        ``files`` guards the parent's files while a subtask copies them.
        """
        settings = self.settings()
        item_id = item["id"]
        if parent is not None:
            seed_from, copied_from = self._user_data(user_id, parent["home_thread_id"]), parent["home_thread_id"]
        else:
            seed_from, copied_from = await self._source(user_id, item)
        async with files or nullcontext():
            thread_id, seed = await self._home(runs, user_id, item, assistant=item["assignee"], seed_from=seed_from, copied_from=copied_from)
            home = self._user_data(user_id, thread_id)
            if parent is None:
                await self._refresh(user_id, item, seed=seed, home=home, source=seed_from)
            elif _last(item, "work", TIDY).get("kind") == TIDY:
                await self._renew(user_id, item, seed=seed, home=home, parent_home=seed_from)
            elif item.get("home_thread_id") or _worked_in(item):
                await self._catch_up(user_id, item, seed=seed, home=home, parent_home=seed_from)
            away = await self._away(user_id, item)
        item = await self._set(user_id, item_id, status="in_progress", phase="working", waiting_on=None, blocked_reason=None)
        round_no = item.get("review_round") or 0
        listing = self._last_feedback(item) == (None, None) or not finished(_last(item, "work", "continued", "merge_conflict", TIDY))
        model = await self._model(user_id, item["assignee"], item, parent)
        reviewer = item.get("reviewer_agent") if settings.max_review_rounds > 0 else None
        limits, earlier = await self._limits(user_id, item), await self._earlier(user_id, parent or item)
        while True:
            (feedback, asked), heard = self._last_feedback(item), _heard(item)
            said = await self._said_before(user_id, parent["id"], asked) if parent is not None else []
            siblings = await self._siblings(user_id, item, away)
            # After the first round the thread already knows its files.
            listed = await asyncio.to_thread(file_list, home) if listing else None
            status, stop_reason, run_id = await self._run(
                runs,
                thread_id=thread_id,
                message=worker_prompt(item, parent=parent, feedback=feedback, round_no=round_no, siblings=siblings, files=listed, limits=limits, asked=asked, said=said, earlier=earlier)
                + beside_section(await self._beside(user_id, parent or item)),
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
            verdict, tests = (view.verification or {}).get("verdict"), _tests_run(view.verification)
            # A question ends the run as a success, with the work still undone.
            request = extract_unanswered_human_input_request(messages) if status == "success" else None
            question = request["question"][:2000] if request else None
            item = await self._set(
                user_id,
                item_id,
                {
                    "kind": "work",
                    "round": round_no,
                    "heard": heard,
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
                    **({"tests": tests} if tests else {}),
                },
            )
            agent = item["assignee"]
            if status == "waiting_for_input":
                raise _Blocked(f"{agent} is waiting for your answer in its thread. Answer there, then start the item again.", stop={"code": "asks_in_thread", "agent": agent})
            if status != "success":
                raise await self._ended("worker", status, stop_reason, user_id=user_id, run_id=run_id, replan=status == "timeout" or is_budget_stop(stop_reason))
            if question:
                raise _Blocked(f"{agent} asks: {question}\nAnswer in its thread or add the answer to the item's description, then start the item again.", stop={"code": "asks", "agent": agent, "question": question})
            if notes_left(item, *_WORKED):
                # The owner said something meanwhile, so this is not yet the result to look at.
                round_no += 1
                item = await self._set(user_id, item_id, phase="working", review_round=round_no)
                continue
            checked = await self._check(user_id, item, seed=seed, home=home, changed=view.changed, alone=not await self._siblings(user_id, item, away), round_no=round_no)
            if checked is not None:
                item, found = checked, _last(checked, CHECKS)
                if found["decision"] == "CHANGES":
                    if (stopped := self._stopped(item, found, subtask=parent is not None, kind=CHECKS)) and not await self._more(user_id, item_id, *_WORKED):
                        if parent is not None:
                            raise stopped
                        await self._finish(runs, user_id, item, view.changed, objection=(stopped, found["notes"]))
                        return
                    round_no += 1
                    item = await self._set(user_id, item_id, phase="working", review_round=round_no)
                    continue
            if not reviewer:
                if verdict == "failed":
                    failing = [{"path": f.get("path"), "error": str(f.get("error") or "")[:300]} for f in (view.verification or {}).get("files_failing") or []]
                    raise _Blocked("The host's checks failed on the written files: " + "; ".join(f"{f['path']}: {f['error']}" for f in failing)[:1000], replan=True, stop={"code": "checks", "files": failing[:20]})
                if not await self._more(user_id, item_id, *_WORKED):
                    await self._finish(runs, user_id, item, view.changed)
                    return
                round_no += 1
                item = await self._set(user_id, item_id, phase="working", review_round=round_no)
                continue
            await self._set(user_id, item_id, status="in_review", phase="reviewing")
            review = await self._review(runs, user_id, item, reviewer=reviewer, view=view, reply=reply, seed=seed, home=home, parent=parent, away=away, refused=refused)
            item = await self._set(user_id, item_id, {"kind": "review", "round": round_no, **review})
            more = (review["decision"] == "APPROVE" or self._stopped(item, review, subtask=parent is not None) is not None) and await self._more(user_id, item_id, *_WORKED)
            if review["decision"] == "APPROVE" and not more:
                # The rare faults of a subtask wait until every subtask is merged, so that nobody waits for them.
                if parent is None and settings.fix_later and (points := to_tidy(item.get("history"))):
                    round_no += 1
                    item = await self._set(user_id, item_id, {"kind": TIDY, "points": points}, status="in_progress", phase="working", review_round=round_no)
                    continue
                await self._finish(runs, user_id, item, view.changed)
                return
            if not more and (stopped := self._stopped(item, review, subtask=parent is not None)):
                if parent is not None:
                    raise stopped
                await self._finish(runs, user_id, item, view.changed, objection=(stopped, review["notes"]))
                return
            round_no += 1
            item = await self._set(user_id, item_id, status="in_progress", phase="working", review_round=round_no)

    async def _away(self, user_id: str, item: Mapping[str, Any]) -> list[dict[str, Any]]:
        """The other subtasks of the same item whose results are not in the common files yet."""
        if item["parent_id"] is None:
            return []
        parent, parts = await self._own(user_id, item["parent_id"]), await self.items.list(user_id=user_id, parent_id=item["parent_id"])
        unmerged = {c["id"] for c in _unmerged(parent, parts)}
        return [c for c in parts if c["id"] != item["id"] and (c["status"] not in ("done", "cancelled") or c["id"] in unmerged)]

    async def _waited_for(self, user_id: str, item: Mapping[str, Any]) -> bool:
        """Whether another subtask starts only on the result of this one."""
        if tidied(item.get("history")):
            return False
        return any(_builds_on(c, item) for c in await self._away(user_id, item))

    async def _siblings(self, user_id: str, item: Mapping[str, Any], away: Sequence[Mapping[str, Any]]) -> list[str]:
        """The subtasks whose results this one does not have: those ``away`` when it got its files, also when they have ended since, and those planned later."""
        parts = {c["id"]: c for c in (*away, *await self._away(user_id, item))}
        lines = []
        for c in sorted(parts.values(), key=lambda c: c["number"]):
            lines.append(f"- {item_key(c)} {c['title']} (`{c['assignee']}`)")
            # The lead wrote these tasks at the same time. Only their text tells which names they will look for.
            if c.get("description") and _builds_on(c, item):
                lines.append(f"  It builds on the result of {item_key(item)}, which therefore has to fit the file names and calls in its task: {' '.join(c['description'].split())[:_BUILDS_ON_CHARS]}")
        return lines

    def _stopped(self, item: Mapping[str, Any], review: Mapping[str, Any], *, subtask: bool, kind: str = "review") -> _Blocked | None:
        """Whether the work ends at this review, or run of the tests, that asked for changes, and why."""
        settings, history, still = self.settings(), item.get("history"), blocking(standing(item.get("history"), kind))
        used, reviewer, notes = rounds_used(history), review["agent"], review["notes"]
        rounds = max(settings.max_review_rounds, 1 if kind == CHECKS else 0)
        # The worker first fixes what it can, so the lead gets only what is left.
        if subtask and still and all(point["kind"] == ELSEWHERE for point in still):
            code, reason = "elsewhere", f"{reviewer} found something that this subtask cannot change itself:\n{notes}"
        # Without a reviewer the limit can be 0. What the server finds still gets one fix.
        elif any(point["tries"] > rounds for point in still):
            ending = f"after {rounds} round{'' if rounds == 1 else 's'}:\n{notes}"
            code, reason = "same_point", f"The server still finds the same errors {ending}" if kind == CHECKS else f"{reviewer} still asks for changes {ending}"
        elif used >= settings.max_work_rounds:
            code, reason = "rounds", f"{reviewer} still asks for changes after {used} runs of the work:\n{notes}"
        else:
            return None
        # A review without sorted points has only its words, which the reason holds.
        facts = {"code": code, "agent": reviewer, "rounds": used, "fixed": solved(history, len(still), kind), "points": still} if review.get("points") else None
        return _Blocked(reason, replan=True, stop=facts)

    async def _checks_of(self, user_id: str, item: Mapping[str, Any], *, by_owner: bool = False) -> _Checks | str:
        """How this item's project runs its code, or why it does not.

        A deployment that wants an approval for the test tool gets no run that nobody asked for.
        """
        if not item.get("project_id"):
            return "no_project"
        project = await self._app.state.project_repo.get(item["project_id"], user_id=user_id)
        if project is None or project.get("status") != "active":
            return "off"
        config = await asyncio.to_thread(get_app_config)
        if not uses_local_sandbox_provider(config) or not by_owner and refused_unattended(config.hitl_approval, "run_project_tests", workspace_only=True):
            return "off"
        chosen = pinned_checks(project)
        image = check_image(item["project_id"], user_id, config, chosen)
        return _Checks(image, (chosen or {}).get("entry"), page_browser(config)) if image else "off"

    async def _check(self, user_id: str, item: Mapping[str, Any], *, seed: Path, home: Path, changed: list[str], alone: bool = True, round_no: int | None = None, by_owner: bool = False) -> dict[str, Any] | None:
        """Run the project's tests on a result, open its pages, and keep what that says; returns the item, or None when the project's checks are off.

        ``alone`` is false while other agents' parts are open: a test can fail
        because of those, so a failure is then told and does not send the work back.
        """
        checks = await self._checks_of(user_id, item, by_owner=by_owner)
        if isinstance(checks, str):
            return None
        if not by_owner:
            await self._set(user_id, item["id"], phase="checking")
        cancelled = threading.Event()
        files = {"home": home, "seed": seed, "changed": changed, "cancelled": cancelled}
        tests, pages = not_run("unavailable"), None
        try:
            tests = await run_sync_lifecycle_operation(partial(check_tests, checks.image, **files), _on_cancel=cancelled.set)
            if checks.browser:
                pages = await run_sync_lifecycle_operation(partial(check_pages, checks.image, **files, entry=checks.entry, browser=checks.browser), _on_cancel=cancelled.set)
        except Exception:
            # The checks are a service to the work. Never let them end it.
            logger.warning("The server's checks failed for work item %s", item["id"], exc_info=True)
        earlier = standing(item.get("history"), CHECKS)
        parts = (*await self.items.list(user_id=user_id, parent_id=item["id"]), item)
        taken = [entry for part in parts for entry in part.get("history") or [] if entry.get("kind") == "taken"]
        settled = {point["test"] for entry in taken for point in entry.get("points") or [] if point.get("test")}
        entry = checks_entry(tests, pages, earlier=earlier, blocks=alone and not by_owner, settled=settled)
        points = count_tries(entry["points"], earlier)
        entry |= {"agent": SERVER, "points": points, "notes": points_text(points)[:MAX_NOTES]}
        entry |= {**({"round": round_no} if round_no is not None else {}), **({"by_owner": True} if by_owner else {})}
        return await self._set(user_id, item["id"], {"kind": CHECKS, **entry})

    async def _said(self, user_id: str, item_id: str) -> list[dict[str, str]]:
        """What the owner has said so far about the item and all its subtasks.

        Without what the lead still has to plan: an agent that reads it now would
        do it in the wrong subtask, and a reviewer would miss it in this one.
        """
        item = await self.items.get(item_id, user_id=user_id)
        if item is None:
            raise _Blocked("The item was deleted.")
        children = await self.items.list(user_id=user_id, parent_id=item_id)
        unplanned = {(entry.get("at"), entry.get("notes")) for entry in notes_left(item, *_PLANS)} if children else set()
        return [word for word in owner_said(item, children) if word["about"] or (word["at"], word["text"]) not in unplanned]

    async def _limits(self, user_id: str, item: Mapping[str, Any]) -> str | None:
        """What this item's agents cannot run, as this deployment's sandbox, approvals and test grants stand."""
        config = await asyncio.to_thread(get_app_config)
        shell = is_host_bash_allowed(config) and any(tool.name == "bash" for tool in config.tools) and not refused_unattended(config.hitl_approval, "bash")
        checks = await self._checks_of(user_id, item)
        scripts = script_libraries({}, config) if script_image({}, config) and not refused_unattended(config.hitl_approval, "run_python", workspace_only=True) else None
        return run_limits(shell=shell, tests=not isinstance(checks, str), pages=not isinstance(checks, str) and checks.browser is not None, scripts=scripts)

    @staticmethod
    def _last_feedback(item: Mapping[str, Any]) -> tuple[str | None, str | None]:
        """What the worker has not answered yet: the review, the new plan and the merges since it last finished its work, and the owner's notes.

        A run that failed, timed out or asked something has answered nothing.
        """
        open_notes: list[str] = []
        checked = False
        for entry in reversed(item.get("history") or []):
            kind = entry.get("kind")
            if finished(entry) or kind == "taken" or (kind == "review" and entry.get("decision") == "APPROVE"):
                break
            if kind == TIDY:
                note = _tidy_note(entry.get("points") or [])
            elif kind == "continued":
                note = "The lead has changed the plan since then. Read above what to do now; your files hold what you had, and the results that were merged in the meantime."
                if entry.get("from"):
                    note = f"This subtask was with the agent `{entry['from']}` until now. Its work is in your files. Its last reply was:\n{(_last(item, 'work').get('reply') or '(no reply)')[:2000]}"
            elif kind == "merge_conflict" or (kind == "review" and entry.get("decision") == "CHANGES"):
                note = review_text(entry)
            elif kind == CHECKS and not checked:
                # The owner can run the check again on the same files. Only the last run says how they are.
                checked = True
                if not entry.get("points") or not (entry.get("decision") == "CHANGES" or entry.get("by_owner")):
                    continue
                note = f"The server ran the project's tests and opened its pages after your work. This was right before your work, or is new, and is broken now:\n{review_text(entry)}"
            else:
                continue
            if note not in open_notes:
                open_notes.insert(0, note)
        return "\n\n".join(open_notes) or None, _words(notes_left(item, *_WORKED))

    async def _finish(self, runs: Any, user_id: str, item: Mapping[str, Any], changed: list[str], *, objection: tuple[_Blocked, str] | None = None) -> None:
        """The work is done and reviewed: a subtask is done, a whole item waits for its owner.

        ``objection`` holds why the work ended and the notes of the reviewer, or
        of the server's run, that still asks for changes. Then the owner always
        decides: to take the result as it is, or to send it back.
        """
        item_id, entry, reason = item["id"], {"changed": changed[:200]}, None
        if objection:
            stopped, entry["objection"] = objection
            reason = stopped.reason
            if stopped.stop:
                entry["stop"] = stopped.stop
            last = _last(item, *REVIEWS, CHECKS)
            # Work that stopped at the server's check was not reviewed again, so nobody knows whether the last review's points are solved.
            unknown = [point for kind in REVIEWS for point in blocking(standing(item.get("history"), kind))] if last.get("kind") == CHECKS else []
            if still := [*blocking(last.get("points")), *unknown]:
                entry["objection_points"] = still
        if item.get("home_thread_id"):
            home = self._user_data(user_id, item["home_thread_id"])
            if deleted := await asyncio.to_thread(lambda: [rel for rel in entry["changed"] if not (home / rel).is_file()]):
                entry["deleted"] = deleted
        if item.get("parent_id") is not None:
            await self._set(user_id, item_id, {"kind": "done", **entry}, status="done", phase=None, waiting_on=None)
            return
        if points := await self._small_points(user_id, item):
            entry["points"] = points
        tested = await self._tested(user_id, item)
        if not tested:
            entry["not_run"] = True
        checks = await self._checks_of(user_id, item)
        entry["checks"] = await self._found(user_id, item) or unchecked(checks if isinstance(checks, str) else "unavailable", tested)
        # A fault that is left is for the owner to judge, also when it is rare.
        unattended = item.get("acceptance") is False and objection is None and not rare(entry.get("points"))
        if unattended and not item.get("source_thread_id"):
            # Nobody has to look, and there is no chat to bring the files to.
            await self._set(user_id, item_id, {"kind": "done", **entry}, status="done", phase=None, waiting_on=None)
            return
        await self._set(user_id, item_id, {"kind": "ready", **entry}, status="blocked", phase=None, waiting_on=ACCEPTANCE, blocked_reason=reason)
        if not unattended:
            return
        try:
            async with runs.host_request("runs:create") as request:
                await await_drained(self._accept(request, user_id, item_id, keep_both=False, by_itself=True))
            await self.settle(None, user_id=user_id, item_id=item_id, runs=runs)
        except Exception as exc:
            # The result is safe in the item, so the owner decides like for any other.
            logger.warning("Work board item %s could not deliver its result by itself", item_id, exc_info=True)
            await self._set(user_id, item_id, blocked_reason=f"The result could not go into the conversation by itself: {getattr(exc, 'detail', None) or exc}")

    async def _found(self, user_id: str, item: Mapping[str, Any]) -> dict[str, Any] | None:
        """What the server's last run found about the result as it is now, or about the one part that it consists of."""
        if found := shown_checks(item.get("history")):
            return found
        last = next((h for h in reversed(item.get("history") or []) if h.get("kind") == "work" or h.get("kind") == "merged" and h.get("files")), {})
        if last.get("kind") != "merged" or last.get("combined"):
            return None
        part = await self.items.get(last["subtask"], user_id=user_id)
        return shown_checks(part.get("history")) if part is not None else None

    async def _tested(self, user_id: str, item: Mapping[str, Any]) -> str | None:
        """How the tests ended on the result as it is now, and not only on a part or an older state of it; None when nobody ran them."""
        for entry in reversed(item.get("history") or []):
            if entry.get("kind") in ("combined_review", CHECKS) and entry.get("tests"):
                return entry["tests"]
            if entry.get("kind") == "merged" and entry.get("files"):
                # The last subtask worked on everything before it, unless others were merged meanwhile.
                part = None if entry.get("combined") else await self.items.get(entry["subtask"], user_id=user_id)
                return _ran_tests(part) if part is not None else None
        return _ran_tests(item)

    async def _small_points(self, user_id: str, item: Mapping[str, Any]) -> list[dict[str, Any]]:
        """The points that did not block a result, for its owner to pick from.

        They come from the last review of each part, a part taken as it is
        included, without those that the owner has sent back. A review of the
        combined result that was given the small points of the parts replaces
        them: it left out what later work solved and what several parts named.
        """
        whole = _last(item, "combined_review")
        settled = whole.get("at") or "" if whole.get("parts_noted") else ""
        back = self._sent_back(item)
        found = []
        for part in (*await self.items.list(user_id=user_id, parent_id=item["id"], statuses=("done",)), item):
            review = _last(part, "review")
            own = [] if settled and part["id"] != item["id"] and (review.get("at") or "") <= settled else lesser(review.get("points"))
            for point in [*own, *(_last(part, "taken").get("points") or []), *lesser(_last(part, "combined_review").get("points"))]:
                if point["problem"] not in back:
                    # A review of the whole keeps the extra faults of the parts, which still belong to those.
                    found.append({"key": item_key(part), **{k: v for k, v in point.items() if k not in ("tries", "again")}})
        return found[:40]

    @staticmethod
    def _sent_back(item: Mapping[str, Any]) -> str:
        """The owner's notes, which hold the words of every point that they picked to be fixed."""
        return "\n".join(h.get("notes") or "" for h in item.get("history") or [] if h.get("kind") == "feedback")

    async def _weigh(self, runs: Any, user_id: str, points: list[dict[str, Any]], *, words: str, task: str | None, thread_id: str, run_id: str) -> list[dict[str, Any]]:
        """A second look at the points that would send work back, by the model that raised them; the points as they are when it fails."""
        from app.gateway.deps import get_run_manager

        places = to_weigh(points)
        if not places or not self.settings().weigh_points:
            return points
        try:
            text = weigh_text([points[place] for place in places], words=words, task=task)
            config = await asyncio.to_thread(get_app_config)
            async with runs.host_request("runs:create", thread_id) as request, thread_model_policy(request, thread_id):
                # The run that has just ended was allowed to use this model.
                run = await get_run_manager(request).get(run_id, user_id=user_id)
                model = config.get_model_config(run.model_name) if run is not None and run.model_name else next(iter(config.models), None)
                for last in (False, True):
                    call = run_oneshot_llm_detailed(
                        system_instruction=WEIGH_RULES, user_content=text, run_name="work_review_weigh", app_config=config, model_name=model and model.name, thread_id=thread_id, thinking_enabled=bool(model and model.supports_thinking)
                    )
                    answer = (await asyncio.wait_for(call, _WEIGH_SECONDS)).text
                    try:
                        return weighed(points, answer)
                    except ValueError:
                        if last:
                            raise
        except Exception:
            # Work that goes back once too often costs a run. A lost fault costs the owner more.
            logger.warning("The points of review run %s could not be weighed, so all of them count", run_id, exc_info=True)
        return points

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
        away: Sequence[Mapping[str, Any]] = (),
        refused: list[str] | None = None,
        kind: str = "review",
    ) -> dict[str, Any]:
        """Run the reviewer; returns the history entry of its review, without the kind. Raises _Blocked without a decision."""
        thread_id = await self._create_thread(runs, item, assistant=reviewer, role="review", title=f"Review {item_key(item)}", copied_from=item["home_thread_id"])
        target = self._user_data(user_id, thread_id)
        earlier, noted = standing(item.get("history"), kind), remarks(item.get("history"), kind)
        if kind == "combined_review":
            noted = lesser(await self._small_points(user_id, item))
        # What the owner picked from them is asked for now, so the reviewer has to look at it.
        back = self._sent_back(item)
        noted = [point for point in noted if point.get("kind") != EXTRA or point["problem"] not in back]

        def prepare() -> None:
            evidence.snapshot_seed(home, target)
            brief = target / _REVIEW_BRIEF
            brief.parent.mkdir(parents=True, exist_ok=True)
            brief.write_text(review_brief(item, worker_reply=reply, view=view, seed_dir=seed, user_data=home, refused=refused, earlier=earlier, noted=noted, checks=shown_checks(item.get("history"))), encoding="utf-8", newline="\n")

        await asyncio.to_thread(prepare)
        present = await asyncio.to_thread(lambda: [rel for rel in view.changed if (target / rel).is_file()])
        said = await self._said(user_id, (parent or item)["id"])
        # Read after the words: whoever sees a wish that the lead has just planned has to see whose it is.
        siblings = await self._siblings(user_id, item, away)
        accepted = await self._earlier(user_id, parent or item)
        message = review_prompt(
            item,
            present,
            parent=parent,
            siblings=siblings,
            limits=await self._limits(user_id, item),
            earlier=bool(earlier),
            said=said,
            whole=kind == "combined_review",
            accepted=accepted,
            later=self.settings().fix_later,
            waited_for=await self._waited_for(user_id, item),
        ) + beside_section(await self._beside(user_id, parent or item))
        tests = None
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
            await runs.settle(thread_id=thread_id, run_id=run_id)
            tests = _tests_run(await runs.run_verification(thread_id=thread_id, run_id=run_id)) or tests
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
            if decision == "CHANGES":
                words = "\n".join([*owner_section(parent or item, said), *(["## Accepted before", accepted] if accepted else [])])
                task = f"{item['title']}\n{item.get('description') or ''}" if parent else None
                points = await self._weigh(runs, user_id, points, words=words, task=task, thread_id=thread_id, run_id=run_id)
                entry["decision"] = decision = "CHANGES" if blocking(points) else "APPROVE"
            # The reviewer was told to leave these to the owner, so they stay until the owner has seen them.
            named = {point["problem"] for point in points}
            points = [*points, *(point for point in extra(noted) if point["problem"] not in named)]
            entry["points"] = count_tries(points, earlier)
            if kind == "combined_review":
                entry["parts_noted"] = True
            entry["notes"] = points_text(to_fix(points) if decision == "CHANGES" else points)[:MAX_NOTES]
        elif decision == "CHANGES":
            entry["tries"] = 1 + max((point["tries"] for point in earlier), default=0)
        if tests:
            entry["tests"] = tests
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
        seed_from, copied_from = await self._source(user_id, item)
        thread_id, seed = await self._home(runs, user_id, item, assistant=team["lead_agent"], seed_from=seed_from, copied_from=copied_from)
        await self._refresh(user_id, item, seed=seed, home=self._user_data(user_id, thread_id), source=seed_from)
        item = await self._own(user_id, item["id"])
        limits, earlier = await self._limits(user_id, item), await self._earlier(user_id, item)
        # The owner may have given a proposal with parts to a team, whose lead then makes the parts anew.
        if not children or (item["assignee_kind"] == "team" and all(c["status"] == "cancelled" for c in children)):
            listed = await asyncio.to_thread(file_list, self._user_data(user_id, thread_id))
            children = await self._plan(
                runs, user_id, item, team=team, members=members, thread_id=thread_id, message=lead_prompt(item, team, members, limit, parallel, listed, limits=limits, asked=_words(notes_left(item, *_PLANS)), earlier=earlier)
            )
        parent_home = self._user_data(user_id, thread_id)
        replans, objection = 0, None
        stuck, question = self._open_question(item, children) if settings.max_replans else (None, None)

        async def listen(now: dict[str, Any], busy: Collection[str]) -> None:
            """The lead fits in what the owner has just said, while the subtasks in ``busy`` go on."""
            nonlocal replans
            words = _words(notes_left(now, *_PLANS)) or ""
            parts = await self.items.list(user_id=user_id, parent_id=now["id"])
            message = addition_prompt(now, team, members, limit, parallel, subtasks=parts, asked=words, limits=limits, said=await self._said_before(user_id, now["id"], words), earlier=earlier, busy=busy)
            await self._plan(runs, user_id, now, team=team, members=members, thread_id=thread_id, message=message, adding=True, busy=busy)
            replans = 0

        while True:
            item = await self._own(user_id, item["id"])
            asked = _words(notes_left(item, *_PLANS))
            if asked is not None:
                replans = 0
            if stuck is not None or asked is not None:
                await self._merge_finished(user_id, item["id"])
            if stuck is not None:
                replans += 1
                children = await self.items.list(user_id=user_id, parent_id=item["id"])
                message = replan_prompt(item, team, members, limit, parallel, blocked=stuck, subtasks=children, question=question, limits=limits, asked=asked, said=await self._said_before(user_id, item["id"], asked), earlier=earlier)
                try:
                    await self._plan(runs, user_id, item, team=team, members=members, thread_id=thread_id, message=message, stuck=stuck)
                except _Blocked as failed:
                    stop = {**failed.stop, "key": item_key(stuck)} if failed.stop else None
                    raise _Blocked(f"Subtask {item_key(stuck)} is blocked: {stuck['blocked_reason']}\n{failed.reason}", stop=stop) from failed
                question = None
            elif asked is not None:
                children = await self.items.list(user_id=user_id, parent_id=item["id"])
                adding, said = any(c["status"] not in ("done", "cancelled") for c in children), await self._said_before(user_id, item["id"], asked)
                if adding:
                    message = addition_prompt(item, team, members, limit, parallel, subtasks=children, asked=asked, limits=limits, said=said, earlier=earlier)
                else:
                    message = integration_prompt(item, team, members, limit, parallel, notes=self._open_in_whole(item), limits=limits, asked=asked, said=said, earlier=earlier)
                await self._plan(runs, user_id, item, team=team, members=members, thread_id=thread_id, message=message, adding=adding)
            stuck = await self._run_subtasks(runs, user_id, item, parallel=parallel, listen=listen, may_replan=lambda: replans < settings.max_replans)
            if stuck is not None or notes_left(await self._own(user_id, item["id"]), *_PLANS):
                continue
            if reviewer and settings.fix_later and await self._tidy(user_id, item["id"]):
                continue
            notes = await self._review_combined(runs, user_id, item["id"], reviewer=reviewer, seed=seed, home=parent_home)
            if (notes is None or replans >= settings.max_replans) and await self._more(user_id, item["id"], *_PLANS):
                continue
            if notes is None:
                break
            if replans >= settings.max_replans:
                last = _last(await self._own(user_id, item["id"]), *REVIEWS, CHECKS)
                who = SERVER if last.get("kind") == CHECKS else reviewer
                stop = {"code": "rounds", "agent": who, "points": still} if (still := blocking(last.get("points"))) else None
                objection = _Blocked(f"{who} asks for changes in the combined result:\n{notes[:MAX_NOTES]}", stop=stop), notes[:MAX_NOTES]
                break
            if notes_left(item := await self._own(user_id, item["id"]), *_PLANS):
                continue
            replans += 1
            message = integration_prompt(item, team, members, limit, parallel, notes=notes, limits=limits, said=await self._said(user_id, item["id"]), earlier=earlier)
            await self._plan(runs, user_id, item, team=team, members=members, thread_id=thread_id, message=message)
        item = await self._own(user_id, item["id"])
        await self._finish(runs, user_id, item, await asyncio.to_thread(evidence.changed_files, seed, parent_home), objection=objection)

    async def _tidy(self, user_id: str, item_id: str) -> bool:
        """Open the merged subtasks whose rare faults had no round yet; returns whether there were any."""
        left = [(part, points) for part in await self.items.list(user_id=user_id, parent_id=item_id, statuses=("done",)) if (points := to_tidy(part.get("history")))]
        for part, points in left:
            await self._set(user_id, part["id"], {"kind": TIDY, "points": points}, status="todo", phase=None, review_round=(part.get("review_round") or 0) + 1)
        if left:
            await self._set(user_id, item_id, {"kind": TIDY, "subtasks": [part["id"] for part, _ in left], "keys": [item_key(part) for part, _ in left]})
        return bool(left)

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

    async def _run_subtasks(self, runs: Any, user_id: str, item: dict[str, Any], *, parallel: int, listen: Callable[[dict[str, Any], Collection[str]], Awaitable[None]], may_replan: Callable[[], bool]) -> dict[str, Any] | None:
        """Run every open subtask as its dependencies allow and merge the results.

        Once one is blocked no other starts, and the running ones finish first,
        so their approved work is kept. When the owner says something, ``listen``
        has the lead plan it while the running ones go on; until its plan is
        there no other starts. Returns the blocked subtask when the lead
        may replace it, None when all are merged; raises ``_Blocked`` otherwise.
        """
        files = asyncio.Lock()
        running: dict[asyncio.Task[None], dict[str, Any]] = {}
        blocked: list[tuple[dict[str, Any], _Blocked]] = []
        planning: asyncio.Task[None] | None = None
        unplanned: _Blocked | None = None
        spoken = self._spoken.setdefault(item["id"], asyncio.Event())
        waking: asyncio.Task[Any] | None = None
        try:
            while True:
                # Cleared before the read, so that words that come after it wake the wait below.
                spoken.clear()
                parent = await self.items.get(item["id"], user_id=user_id)
                if parent is None:
                    raise _Blocked("The item was deleted.")
                told = bool(notes_left(parent, *_PLANS))
                children = await self.items.list(user_id=user_id, parent_id=item["id"])
                started = [child["id"] for child in running.values()]
                unmerged = {c["id"] for c in _unmerged(parent, children)}
                still_open = [c for c in children if c["status"] not in ("done", "cancelled") or c["id"] in unmerged]
                open_ids = {c["id"] for c in still_open}
                for position, child in enumerate(still_open):
                    waits_for = {c["id"] for c in still_open[:position]} if child.get("depends_on") is None else open_ids.intersection(child["depends_on"])
                    if blocked or told or planning or len(running) >= parallel or child["id"] in started or waits_for:
                        continue
                    task = asyncio.create_task(self._run_subtask(runs, user_id, child, parent=parent, files=files), name=f"work-board:{child['id']}")
                    running[task] = child
                if told and running and planning is None and not blocked and unplanned is None:
                    planning = asyncio.create_task(listen(parent, frozenset(started)), name=f"work-board-plan:{item['id']}")
                if not running and planning is None:
                    break
                if planning is None:
                    await self._set(user_id, item["id"], status="in_progress", phase=self._subtask_phase(list(running.values())))
                if waking is None or waking.done():
                    waking = asyncio.create_task(spoken.wait())
                finished, _ = await asyncio.wait({*running, waking, *([planning] if planning else [])}, return_when=asyncio.FIRST_COMPLETED)
                if planning in finished:
                    done, planning = planning, None
                    try:
                        done.result()
                    except _Blocked as exc:
                        unplanned = exc
                    except Exception as exc:
                        logger.exception("The new plan of work board item %s failed", item["id"])
                        unplanned = _Blocked(f"The board step failed: {exc}")
                for task in finished & running.keys():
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
            left = [*running, *([planning] if planning else [])]
            for task in left:
                task.cancel()
            await asyncio.gather(*left, return_exceptions=True)
            raise
        finally:
            if waking is not None:
                waking.cancel()
        if unplanned is not None:
            raise unplanned
        if not blocked:
            if told:
                return None
            if still_open:
                raise _Blocked("The open subtasks wait for each other: " + ", ".join(item_key(c) for c in still_open))
            return None
        if (may_replan() or told) and all(exc.replan for _, exc in blocked):
            return await self.items.get(blocked[0][0]["id"], user_id=user_id)
        raise _subtasks_blocked([(child, exc.reason) for child, exc in blocked]) from blocked[0][1]

    @staticmethod
    def _subtask_phase(running: list[dict[str, Any]]) -> str:
        keys = [item_key(child) for child in running]
        name = "tidy" if all(tidied(child.get("history")) for child in running) else "subtask" if len(keys) == 1 else "subtasks"
        text = f"{name} {', '.join(keys)}"
        return text if len(text) <= 32 else f"{name} {keys[0]} +{len(keys) - 1}"

    async def _run_subtask(self, runs: Any, user_id: str, child: dict[str, Any], *, parent: dict[str, Any], files: asyncio.Lock) -> None:
        """Work, review and merge one subtask; a merge conflict sends it back to its worker."""
        try:
            for attempt in range(_MAX_MERGE_CONFLICTS + 1):
                if child["status"] != "done":
                    self._closing.discard(child["id"])
                    await self._run_agent_item(runs, user_id, child, parent=parent, files=files)
                conflicts = await self._merge_subtask(user_id, child["id"], parent=parent, files=files, last=attempt == _MAX_MERGE_CONFLICTS)
                if not conflicts:
                    return
                child = await self.items.get(child["id"], user_id=user_id)
        finally:
            self._closing.discard(child["id"])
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

    async def _renew(self, user_id: str, child: Mapping[str, Any], *, seed: Path, home: Path, parent_home: Path) -> None:
        """Give a subtask that opens again after its merge the common files as they are now. Its own work is in them, and others may have built on it."""
        differ = {*await asyncio.to_thread(evidence.changed_files, seed, parent_home), *await asyncio.to_thread(evidence.changed_files, seed, home)}
        await self._move(user_id, child["id"], seed=seed, home=home, parent_home=parent_home, changed=[], ahead=sorted(differ), conflicts=[])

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
        """Review the whole result when it holds the changes of more than one subtask.

        Every other review saw one subtask, also when they ran one after another,
        so nobody has checked that all the owner asked for is there. Returns the
        notes when the reviewer asks for changes, None when there is nothing to do.
        """
        item = await self.items.get(item_id, user_id=user_id)
        if item is None:
            raise _Blocked("The item was deleted.")
        merged, unseen = set(), False
        for entry in item.get("history") or []:
            if entry.get("kind") == "merged" and entry.get("files"):
                merged.add(entry.get("subtask"))
                unseen = True
            elif entry.get("kind") == "combined_review" and entry.get("decision") == "APPROVE":
                unseen = False
        # A part's errors were only told while other parts were open. Now nothing else can be the reason.
        whole = len(merged) > 1 and unseen
        if not whole and not (merged and await self._only_told(user_id, item_id)):
            return None
        view = RunView(label=item_key(item), thread_id=item["home_thread_id"], status="success")
        view.changed = await asyncio.to_thread(evidence.changed_files, seed, home)
        checked = await self._check(user_id, item, seed=seed, home=home, changed=view.changed)
        if checked is not None:
            item, found = checked, _last(checked, CHECKS)
            if found["decision"] == "CHANGES":
                return f"{checks_text(found['checks'])}\n{review_text(found)}"
        if reviewer is None or not whole:
            return None
        await self._set(user_id, item_id, status="in_review", phase="reviewing")
        replies = []
        for child in await self.items.list(user_id=user_id, parent_id=item_id, statuses=("done",)):
            replies.append(f"### {item_key(child)} {child['title']} (`{child['assignee']}`)\n{_last(child, 'work').get('reply') or '(no reply)'}")
        review = await self._review(runs, user_id, item, reviewer=reviewer, view=view, reply="\n\n".join(replies), seed=seed, home=home, kind="combined_review")
        await self._set(user_id, item_id, {"kind": "combined_review", **review})
        return review_text(review) or "(no notes)" if review["decision"] == "CHANGES" else None

    async def _only_told(self, user_id: str, item_id: str) -> bool:
        """Whether the server's last look at a finished part found errors that nobody had to fix."""
        parts = await self.items.list(user_id=user_id, parent_id=item_id, statuses=("done",))
        return any(found.get("points") and found.get("decision") is None for found in (_last(part, CHECKS) for part in parts))

    @staticmethod
    def _open_in_whole(item: Mapping[str, Any]) -> str | None:
        """What the last looks at the merged result asked for, and no plan has answered yet."""
        notes, checked = [], False
        for entry in reversed(item.get("history") or []):
            if entry.get("kind") in ("planned", "replanned"):
                break
            if entry.get("kind") == CHECKS and not checked:
                # The owner can run the check again after the review.
                checked = True
                if entry.get("points"):
                    notes.insert(0, f"{SERVER} found:\n{review_text(entry)}")
            elif entry.get("kind") == "combined_review":
                if entry.get("decision") == "CHANGES":
                    notes.insert(0, review_text(entry))
                break
        return "\n\n".join(notes) or None

    @staticmethod
    def _open_question(item: Mapping[str, Any], subtasks: list[dict[str, Any]]) -> tuple[dict[str, Any] | None, str | None]:
        """The subtask and the question the lead stopped at, when no plan followed."""
        last = next((h for h in reversed(item.get("history") or []) if h.get("kind") in ("needs_user", "replanned")), None)
        if last is None or last["kind"] != "needs_user":
            return None, None
        return next(((s, last["question"]) for s in subtasks if s["id"] == last.get("subtask") and s["status"] == "blocked"), (None, None))

    async def _plan(
        self, runs: Any, user_id: str, item: dict[str, Any], *, team: Mapping[str, Any], members: list[Mapping[str, str]], thread_id: str, message: str, stuck: dict[str, Any] | None = None, adding: bool = False, busy: Collection[str] = ()
    ) -> list[dict[str, Any]]:
        """Runs the lead and stores its plan; with ``stuck`` or ``adding`` it changes the plan of everything unfinished.

        The subtasks in ``busy`` run meanwhile, and are left alone also when they end before the plan is stored.
        Returns all subtasks of the item in the order they run.
        """
        await self._set(user_id, item["id"], phase="replanning" if stuck or adding else "planning")
        heard = _heard(item)
        names, limit, parallel = {m["agent"] for m in members}, self.settings().max_subtasks, self.settings().max_parallel_subtasks > 1
        by_team = {"assignee_kind": "agent", "reviewer_agent": team.get("reviewer_agent")}
        error, model = "", await self._model(user_id, team["lead_agent"], item)
        message += beside_section(await self._beside(user_id, item))
        attempt, late = 1, set()
        while attempt <= 2:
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
                if stuck or adding:
                    # No subtask can end between the look at it and a note for its agent.
                    async with self._telling:
                        children = await self.items.list(user_id=user_id, parent_id=item["id"])
                        unfinished = [c for c in children if c["status"] not in ("done", "cancelled") or c["id"] in busy]
                        ended = {c["id"] for c in unfinished if c["status"] in ("done", "cancelled") or c["id"] in self._closing}
                        order, dropped = parse_replan(reply, names, limit, unfinished, parallel=parallel, in_place=adding, busy=busy, ended=ended)
                        if not order and not any(c["status"] == "done" for c in children):
                            raise ValueError("it leaves nothing to do")
                        added = await self._change_plan(user_id, item["id"], unfinished, order, dropped, by_team=by_team, stuck=stuck, run_id=run_id, heard=heard)
                else:
                    plan = parse_subtasks(reply, names, limit, parallel=parallel)
            except ValueError as exc:
                error = str(exc)
                await self._set(user_id, item["id"], {"kind": "plan_rejected", "attempt": attempt, "run_id": run_id, "error": error})
                message = f"Your plan was rejected: {error}. Reply again with a valid ```subtasks block."
                # The lead could not know that a subtask ended while it planned, so each one is excused once.
                if isinstance(exc, FinishedMeanwhile) and not late.issuperset(exc.keys):
                    late.update(exc.keys)
                else:
                    attempt += 1
                continue
            if not stuck and not adding:
                added = await self.items.write_plan(item["id"], user_id=user_id, subtasks=[{**entry, **by_team} for entry in plan])
            if added is None:
                raise _Blocked("The item was deleted.")
            if not stuck and not adding:
                await self._set(user_id, item["id"], {"kind": "planned", "run_id": run_id, "heard": heard, "subtasks": _planned(added)})
            return await self.items.list(user_id=user_id, parent_id=item["id"])
        raise _Blocked(f"The lead's plan was rejected twice: {error}", stop={"code": "plan_rejected", "error": error})

    async def _change_plan(
        self, user_id: str, item_id: str, unfinished: list[dict[str, Any]], order: list[dict[str, Any]], dropped: dict[str, str], *, by_team: Mapping[str, Any], stuck: Mapping[str, Any] | None, run_id: str, heard: int
    ) -> list[dict[str, Any]] | None:
        """Store what the lead changed: the unfinished subtasks go on as the ones they are."""
        parts = {part["id"]: part for part in unfinished}
        for entry in order:
            if entry["id"] is None:
                entry["fields"].update(by_team)
            elif note := entry.get("note"):
                entry["fields"]["description"] = _with_note(parts[entry["id"]].get("description"), note)
            elif "assignee" in entry["fields"]:
                # A thread belongs to one agent; ``_home`` makes a new one with the same files.
                entry["fields"]["home_thread_id"] = None

        def history(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
            added = {number: row for number, (row, entry) in enumerate(zip(rows, order, strict=True), 1) if entry["id"] is None}
            entries = {}
            for number, entry in enumerate(order, 1):
                part = parts.get(entry["id"] or "")
                if entry.get("busy"):
                    if entry.get("note"):
                        # Its agent reads this when the run that is on ends, before anybody reviews it.
                        entries[part["id"]] = {"kind": "feedback", "notes": entry["note"], "live": True, "by_lead": True}
                    continue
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
                "heard": heard,
                # Without a subtask that stopped, the owner's words were the reason.
                **({"key": item_key(stuck), "reason": (stuck.get("blocked_reason") or "")[:1000]} if stuck else {"by_owner": True}),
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
