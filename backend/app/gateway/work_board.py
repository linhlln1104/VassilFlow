"""The work board service: agents work on items, a reviewer agent checks them.

An item assigned to a custom agent gets a home thread bound to that agent. Its
files are the item's workspace: a copy of the source thread's files when the
item names one, empty otherwise. Starting the item runs the agent there. When
the run ends, a reviewer agent reads a copy of the result with the host's own
checks and a diff since the start, and answers APPROVE or CHANGES. CHANGES
sends its notes back to the worker as a new run on the same thread, at most
``work_board.max_review_rounds`` times; then the item is blocked for the user.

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
_VERDICT = re.compile(r"```verdict\s*\n?\s*(APPROVE|CHANGES)\s*\n?```", re.IGNORECASE)
_NOTES = re.compile(r"<notes>(.*?)</notes>", re.DOTALL | re.IGNORECASE)
_SUBTASKS = re.compile(r"```subtasks\s*\n(.*?)```", re.DOTALL | re.IGNORECASE)
_NEEDS_USER = re.compile(r"```needs_user\s*\n(.*?)```", re.DOTALL | re.IGNORECASE)
_MERGE_UPLOADS = "uploads/merge"
_WORK_HEADING = "# Work item"
# Paths a prompt lists, so that an agent can open files without searching first.
_MAX_LISTED_FILES = 80
_MAX_LISTED_EXTRAS = 20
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


def parse_review(text: str) -> tuple[str | None, str]:
    """The reviewer's decision (APPROVE, CHANGES or None) and its notes."""
    matches = _VERDICT.findall(text or "")
    verdict = matches[-1].upper() if matches else None
    notes = _NOTES.search(text or "")
    body = notes.group(1).strip() if notes else _VERDICT.sub("", text or "").strip()
    return verdict, body[:6000]


def parse_subtasks(text: str, members: set[str], limit: int, *, parallel: bool = False) -> list[dict[str, Any]]:
    """The lead's plan; raises ValueError with the reason a retry should fix.

    With ``parallel`` a subtask can carry ``after``, the numbers of the earlier
    subtasks it waits for. One without it waits for all of them.
    """
    match = _SUBTASKS.findall(text or "")
    if not match:
        raise ValueError("no ```subtasks block")
    try:
        data = json.loads(match[-1])
    except json.JSONDecodeError as exc:
        raise ValueError(f"the subtasks block is not JSON: {exc}") from exc
    if not isinstance(data, list) or not data:
        raise ValueError("the subtasks block must be a non-empty JSON list")
    if len(data) > limit:
        raise ValueError(f"at most {limit} subtasks are allowed, got {len(data)}")
    plan: list[dict[str, Any]] = []
    for index, entry in enumerate(data, 1):
        if not isinstance(entry, Mapping):
            raise ValueError(f"subtask {index} is not an object")
        title = str(entry.get("title") or "").strip()
        assignee = str(entry.get("assignee") or "").strip().lower()
        if not title:
            raise ValueError(f"subtask {index} has no title")
        if assignee not in members:
            raise ValueError(f"subtask {index} is assigned to {assignee or 'nobody'}; choose one of: {', '.join(sorted(members))}")
        plan.append({"title": title[:300], "description": str(entry.get("description") or "").strip()[:8000], "assignee": assignee})
        after = entry.get("after") if parallel else None
        if after is not None:
            if not isinstance(after, list) or any(type(n) is not int or not 1 <= n < index for n in after):
                raise ValueError(f"subtask {index}: `after` must be a list with the numbers of earlier subtasks")
            plan[-1]["after"] = sorted(set(after))
    return plan


def _plan_form(parallel: int) -> list[str]:
    example = '{"title": "...", "description": "...", "assignee": "member-name"' + (', "after": []}' if parallel > 1 else "}")
    return ["```subtasks", f"[{example}]", "```", "Write titles and descriptions in the language of the work item."]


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


def _order_rules(limit: int, parallel: int, verb: str, limits: str | None = None) -> list[str]:
    limited = [f"{limits} Do not plan a subtask that needs more than that, and do not make such a run part of what done means. The user runs it."] if limits else []
    if parallel <= 1:
        return [f"{verb} at most {limit} subtasks. They run one after another, in your order, each on the files the earlier ones left, and each is reviewed before the next starts.", *limited]
    return [
        f"{verb} at most {limit} subtasks. Up to {parallel} of them run at the same time, each on its own copy of the files. Each is reviewed, then its changes are merged.",
        "In `after`, list the numbers of the earlier subtasks (the first is 1) whose result this one needs or whose files it also edits. `[]` means it can start at once.",
        "Two subtasks that edit the same file must not run at the same time: order them with `after`, or make them one subtask. Do not split work only to run it in parallel.",
        *limited,
    ]


def worker_prompt(
    item: Mapping[str, Any], *, parent: Mapping[str, Any] | None, feedback: str | None, round_no: int, siblings: list[str] | None = None, files: list[str] | None = None, limits: str | None = None, asked: str | None = None
) -> str:
    lines = [f"{_WORK_HEADING} {item_key(item)}: {item['title']}", ""]
    if parent is not None:
        lines += [f"This is one subtask of {item_key(parent)}: {parent['title']}.", "Earlier subtasks' results are already in your files. Do only this subtask.", ""]
        if parent.get("description"):
            lines += ["## The whole item", parent["description"], ""]
        if siblings:
            lines += ["## Open subtasks of other agents", *siblings, "Leave their part to them. A test that fails only because their part is missing is theirs too: name it in your reply.", ""]
    if item.get("description"):
        lines += ["## What to do", item["description"], ""]
    lines += [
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


def review_prompt(item: Mapping[str, Any], changed: list[str] | None = None, *, parent: Mapping[str, Any] | None = None, siblings: list[str] | None = None, limits: str | None = None, earlier: bool = False) -> str:
    changed = changed or []
    listed = [f"- /mnt/user-data/{rel}" for rel in changed[:_MAX_LISTED_FILES]] + ([f"- and {len(changed) - _MAX_LISTED_FILES} more, named in the brief"] if len(changed) > _MAX_LISTED_FILES else [])
    return "\n".join(
        [
            f"You review work item {item_key(item)}: {item['title']}.",
            *([f"It is one subtask of {item_key(parent)}: {parent['title']}. Judge this subtask only."] if parent else []),
            "",
            *(["## Open subtasks of other agents", *siblings, "What is missing or fails because of these is not a reason for CHANGES. Name it in your notes.", ""] if siblings else []),
            "The worker's files are copied under /mnt/user-data/workspace and /mnt/user-data/outputs. You cannot change them.",
            "Read /mnt/user-data/" + _REVIEW_BRIEF + ": the task, the worker's reply, the host's own checks, and every changed file with its diff since the item started.",
            "The diff of a new file is the whole file, unless the brief says that it was cut. Open a changed file when its diff does not show enough, and open it in the same turn as the brief when you expect to need it.",
            *(["The changed files that exist now:", *listed] if listed else []),
            "Check the result against the task, not against your taste.",
            *(["The last review asked for changes; its notes are in the brief. Check each point in the files first. One that still holds is a reason for CHANGES."] if earlier else []),
            "",
            "APPROVE when the result does what the task asks and has no defect that matters.",
            "CHANGES when something the task asks for is missing or wrong, or a host check failed because of this work. Give concrete notes the worker can act on: the file, the problem, the fix.",
            "A test that failed before this work, and that the task does not ask to fix, is not a reason for CHANGES. Name it in your notes. Use the diff to tell: did this work touch what the test checks?",
            *([f"{limits} A run that could not happen is not a reason for CHANGES, even when the task asks for it. Follow the code by reading it instead, and name in your notes what was not run."] if limits else []),
            "",
            "End your reply with your notes and your decision, exactly in this form:",
            "<notes>",
            "...",
            "</notes>",
            "```verdict",
            "APPROVE or CHANGES",
            "```",
            "Write the notes in the language of the work item.",
        ]
    )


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
            "Team members:",
            *_roster(members),
            "",
            *_files_section(files),
            "Your files are under /mnt/user-data/workspace and /mnt/user-data/outputs; read what you need to plan, but do not do the work yourself.",
            *_order_rules(limit, parallel, "Split the item into", limits),
            "Every subtask costs its own work run and its own review. Use as few as the item needs: one is right for a small item, unless the item asks for more.",
            "Give each subtask to the member whose role fits it, with a description that says what done means.",
            "",
            "End your reply with the plan, exactly in this form:",
            *_plan_form(parallel),
        ]
    )


def integration_prompt(item: Mapping[str, Any], team: Mapping[str, Any], members: list[Mapping[str, str]], limit: int, parallel: int, *, notes: str | None, limits: str | None = None, asked: str | None = None) -> str:
    """Asks the lead for subtasks that fix what the review of the combined result found, or what the owner asks for."""
    return "\n".join(
        [
            f"You lead the team {team['name']}. Every subtask of work item {item_key(item)} is finished and merged into your files, but {'the owner of the item' if asked else 'the reviewer'} asks for changes in the combined result.",
            "",
            f"## The whole item: {item['title']}",
            item.get("description") or "(no description)",
            "",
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
) -> str:
    """Asks the lead for a new plan of everything after the finished subtasks.

    ``question`` is what the lead asked the user last time; the user has started
    the item again since.
    """
    reply = next((h.get("reply") for h in reversed(blocked.get("history") or []) if h.get("kind") == "work"), None)
    done = [f"- {item_key(s)} {s['title']}" for s in subtasks if s["status"] == "done"]
    waiting = [
        f"- {item_key(s)} {s['title']} (`{s['assignee']}`): {s.get('description') or 'no description'}" + (f"\n  Stopped too: {s.get('blocked_reason') or 'no reason'}" if s["status"] == "blocked" else "")
        for s in subtasks
        if s["status"] not in ("done", "cancelled") and s["id"] != blocked["id"]
    ]
    return "\n".join(
        [
            f"You lead the team {team['name']}. Subtask {item_key(blocked)} of work item {item_key(item)} could not be finished. Plan the rest of the item again.",
            "",
            *([f"You asked the user: {question}", "They have started the item again. Their answer is " + ("below." if asked else "in this conversation or in the item's description below."), ""] if question else []),
            *(["## What the owner of the item says", asked, ""] if asked else []),
            f"## The whole item: {item['title']}",
            item.get("description") or "(no description)",
            "",
            f"## The subtask: {blocked['title']} (`{blocked['assignee']}`)",
            blocked.get("description") or "(no description)",
            "",
            "## Why it stopped",
            blocked.get("blocked_reason") or "(no reason)",
            "",
            "## The worker's last reply",
            (reply or "(no reply)")[:2000],
            "",
            "## Finished subtasks, merged into your files",
            *(done or ["(none)"]),
            "",
            "## Subtasks not finished",
            *(waiting or ["(none)"]),
            "",
            "Team members:",
            *_roster(members),
            "",
            "Your new plan replaces the stopped subtask and every subtask not finished. The finished ones stay.",
            "The stopped subtask's changes were not merged: your files hold the finished work only. Read what you need to plan, but do not do the work yourself.",
            "Change what did not work: smaller steps, a description that covers what the review or the check found, or another member. Do not hand out the same subtask unchanged.",
            *_order_rules(limit, parallel, "Give", limits),
            "",
            "End your reply with the new plan, exactly in this form:",
            *_plan_form(parallel),
            "",
            "If only the user can unblock this, for example with a decision, an access or a file, do not plan. End your reply with what you need from them instead:",
            "```needs_user",
            "...",
            "```",
        ]
    )


def review_brief(item: Mapping[str, Any], *, worker_reply: str, view: RunView, seed_dir: Path, user_data: Path, refused: list[str] | None = None, told: list[str] | None = None, earlier: str | None = None) -> str:
    return "\n".join(
        [
            f"# Review brief: {item_key(item)} {item['title']}",
            "",
            "## Task",
            item.get("description") or item["title"],
            "",
            *(["## What the owner told the worker", "The owner of the item wrote this in the worker's thread. It is part of the task.", "", *told, ""] if told else []),
            *(["## What the last review asked for", earlier, ""] if earlier else []),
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
    provider error or a missing verdict stays with the user.
    """

    def __init__(self, reason: str, waiting_on: str = "user", *, replan: bool = False) -> None:
        super().__init__(reason)
        self.reason = reason
        self.waiting_on = waiting_on
        self.replan = replan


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

    async def start(self, runs: Any, *, user_id: str, item_id: str, notes: str | None = None) -> dict[str, Any]:
        """Start an item, approve a proposed one, or send one back with the owner's ``notes``."""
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
            item = await self._set(user_id, item_id, entry, status="in_progress", phase="queued", waiting_on=None, blocked_reason=None)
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
            await self._block(user_id, item_id, blocked.reason, blocked.waiting_on)
        except asyncio.CancelledError:
            await self._put_back(user_id, item_id)
            raise
        except Exception as exc:
            logger.exception("Work board item %s failed", item_id)
            await self._release_subtasks(user_id, item_id)
            await self._block(user_id, item_id, f"The board step failed: {exc}", "user")

    async def _put_back(self, user_id: str, item_id: str) -> None:
        """Return a stopped item to To do; safe to repeat after a write that failed halfway."""
        await self._release_subtasks(user_id, item_id)
        await self.items.append_history(item_id, user_id=user_id, entry={"kind": "stopped"}, status="todo", phase=None, active=None, waiting_on=None, blocked_reason=None)

    async def _release_subtasks(self, user_id: str, item_id: str) -> None:
        """Put back the subtasks that were running; an approved one keeps its status and merges later."""
        for child in await self.items.list(user_id=user_id, parent_id=item_id, statuses=("in_progress", "in_review")):
            await self.items.append_history(child["id"], user_id=user_id, entry={"kind": "stopped"}, status="todo", phase=None, waiting_on=None, blocked_reason=None)

    async def _block(self, user_id: str, item_id: str, reason: str, waiting_on: str) -> None:
        await self.items.append_history(item_id, user_id=user_id, entry={"kind": "blocked", "reason": reason}, status="blocked", phase=None, waiting_on=waiting_on, blocked_reason=reason)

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
                    raise _Blocked("A tool approval is open in the item's thread. Approve or reject it there, then start the item again.") from exc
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

    async def _ended(self, who: str, status: str, stop_reason: str | None, *, user_id: str, run_id: str) -> str:
        """Why a run that did not succeed leaves its item blocked: the model and its error, when known."""
        run = await self._app.state.run_store.get(run_id, user_id=user_id) or {}
        model, error = run.get("model_name"), str(run.get("error") or "").strip()[:500]
        return f"{who} ended {status}" + (f" ({stop_reason})" if stop_reason else "") + (f" on the model {model}" if model else "") + (f": {error}" if error else ".")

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
        thread_id = await self._create_thread(runs, item, assistant=assistant, role="home", title=f"{item_key(item)} {item['title']}"[:200], copied_from=copied_from)
        home = self._user_data(user_id, thread_id)

        def prepare() -> None:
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
        round_no = item.get("review_round") or 0
        feedback, asked = self._last_feedback(item)
        # Notes of the owner open a new set of review rounds.
        last_round = settings.max_review_rounds + (round_no if asked else 0)
        listing = feedback is None and asked is None or not any(h.get("kind") == "work" for h in item.get("history") or [])
        model = await self._model(user_id, item["assignee"], item, parent)
        reviewer = item.get("reviewer_agent") if settings.max_review_rounds > 0 else None
        limits = await self._limits(user_id, item)
        while True:
            item = await self._set(user_id, item_id, status="in_progress", phase="working", waiting_on=None, blocked_reason=None)
            # After the first round the thread already knows its files.
            listed = await asyncio.to_thread(file_list, home) if listing else None
            status, stop_reason, run_id = await self._run(
                runs,
                thread_id=thread_id,
                message=worker_prompt(item, parent=parent, feedback=feedback, round_no=round_no, siblings=siblings, files=listed, limits=limits, asked=asked),
                recursion_limit=settings.worker_recursion_limit,
                step_role=WORK_STEP,
                project_tests=item.get("project_id"),
                model=model,
            )
            listing, asked = False, None
            view = RunView(label=item_key(item), thread_id=thread_id, run_id=run_id, status=status, stop_reason=stop_reason)
            await runs.settle(thread_id=thread_id, run_id=run_id)
            view.verification = await runs.run_verification(thread_id=thread_id, run_id=run_id)
            messages = await self._messages(runs, thread_id)
            reply, refused, told = final_text(messages), refused_tools(messages), owner_words(messages)
            view.changed = await asyncio.to_thread(evidence.changed_files, seed, home)
            verdict = (view.verification or {}).get("verdict")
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
                },
            )
            if status == "waiting_for_input":
                raise _Blocked(f"{item['assignee']} is waiting for your answer in its thread. Answer there, then start the item again.")
            if status != "success":
                raise _Blocked(await self._ended("The worker run", status, stop_reason, user_id=user_id, run_id=run_id), replan=status == "timeout" or is_budget_stop(stop_reason))
            # A question ends the run as a success, with the work still undone.
            if asked := extract_unanswered_human_input_request(messages):
                raise _Blocked(f"{item['assignee']} asks: {asked['question'][:2000]}\nAnswer in its thread or add the answer to the item's description, then start the item again.")
            if not reviewer:
                if verdict == "failed":
                    raise _Blocked("The host's checks failed on the written files: " + "; ".join(f"{f.get('path')}: {f.get('error')}" for f in (view.verification or {}).get("files_failing") or [])[:1000], replan=True)
                await self._finish(runs, user_id, item, view.changed)
                return
            await self._set(user_id, item_id, status="in_review", phase="reviewing")
            earlier = self._last_notes(item, "review")
            told = [*told, *self._owner_notes(item)]
            decision, notes, review_thread, review_run, extra = await self._review(
                runs, user_id, item, reviewer=reviewer, view=view, reply=reply, seed=seed, home=home, parent=parent, siblings=siblings, refused=refused, told=told, earlier=earlier
            )
            await self._set(user_id, item_id, {"kind": "review", "round": round_no, "agent": reviewer, "thread_id": review_thread, "run_id": review_run, "decision": decision, "notes": notes, **extra})
            if decision == "APPROVE":
                await self._finish(runs, user_id, item, view.changed)
                return
            if decision is None:
                raise _Blocked(f"The reviewer {reviewer} gave no verdict. Read its thread, then start the item again.")
            round_no += 1
            if round_no > last_round:
                rounds = f"{settings.max_review_rounds} round{'' if settings.max_review_rounds == 1 else 's'}"
                reason = f"{reviewer} still asks for changes after {rounds}:\n{notes}"
                if parent is not None:
                    raise _Blocked(reason, replan=True)
                await self._finish(runs, user_id, item, view.changed, objection=(reason, notes))
                return
            feedback = notes
            await self._set(user_id, item_id, review_round=round_no)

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
    def _last_notes(item: Mapping[str, Any], kind: str) -> str | None:
        """What the item's last review asked for, when it asked for changes."""
        last = next((h for h in reversed(item.get("history") or []) if h.get("kind") == kind), {})
        return last.get("notes") if last.get("decision") == "CHANGES" else None

    @staticmethod
    def _last_feedback(item: Mapping[str, Any]) -> tuple[str | None, str | None]:
        """What the worker has not answered yet: the notes of a review or a merge, and those of the owner."""
        asked: list[str] = []
        for entry in reversed(item.get("history") or []):
            kind = entry.get("kind")
            if kind == "feedback":
                asked.insert(0, entry.get("notes") or "")
            elif kind == "work" or (kind == "review" and entry.get("decision") != "CHANGES"):
                break
            elif kind in ("review", "merge_conflict"):
                return entry.get("notes"), "\n\n".join(asked) or None
        return None, "\n\n".join(asked) or None

    @staticmethod
    def _owner_notes(item: Mapping[str, Any]) -> list[str]:
        """Everything the owner asked for when they sent the item back."""
        return [h["notes"] for h in item.get("history") or [] if h.get("kind") == "feedback" and h.get("notes")]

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
        if item.get("home_thread_id"):
            home = self._user_data(user_id, item["home_thread_id"])
            if deleted := await asyncio.to_thread(lambda: [rel for rel in entry["changed"] if not (home / rel).is_file()]):
                entry["deleted"] = deleted
        unattended = item.get("acceptance") is False and objection is None
        if item.get("parent_id") is not None or (unattended and not item.get("source_thread_id")):
            await self._set(user_id, item_id, {"kind": "done", **entry}, status="done", phase=None, waiting_on=None)
            return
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
        told: list[str] | None = None,
        earlier: str | None = None,
    ) -> tuple[str | None, str, str, str, dict[str, Any]]:
        thread_id = await self._create_thread(runs, item, assistant=reviewer, role="review", title=f"Review {item_key(item)}", copied_from=item["home_thread_id"])
        target = self._user_data(user_id, thread_id)

        def prepare() -> None:
            evidence.snapshot_seed(home, target)
            brief = target / _REVIEW_BRIEF
            brief.parent.mkdir(parents=True, exist_ok=True)
            brief.write_text(review_brief(item, worker_reply=reply, view=view, seed_dir=seed, user_data=home, refused=refused, told=told, earlier=earlier), encoding="utf-8", newline="\n")

        await asyncio.to_thread(prepare)
        present = await asyncio.to_thread(lambda: [rel for rel in view.changed if (target / rel).is_file()])
        status, stop_reason, run_id = await self._run(
            runs,
            thread_id=thread_id,
            message=review_prompt(item, present, parent=parent, siblings=siblings, limits=await self._limits(user_id, item), earlier=earlier is not None),
            recursion_limit=self.settings().reviewer_recursion_limit,
            step_role=READ_STEP,
            project_tests=item.get("project_id"),
            model=await self._model(user_id, reviewer, item, parent),
        )
        if status != "success":
            raise _Blocked(await self._ended("The reviewer run", status, stop_reason, user_id=user_id, run_id=run_id))
        messages = await self._messages(runs, thread_id)
        decision, notes = parse_review(final_text(messages))
        blocked = refused_tools(messages)
        return decision, notes, thread_id, run_id, {"refused_tools": blocked} if blocked else {}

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
            if stuck is not None:
                replans += 1
                children = await self.items.list(user_id=user_id, parent_id=item["id"])
                message = replan_prompt(item, team, members, limit, parallel, blocked=stuck, subtasks=children, question=question, limits=limits, asked=asked)
                try:
                    await self._plan(runs, user_id, item, team=team, members=members, thread_id=thread_id, message=message, stuck=stuck)
                except _Blocked as failed:
                    raise _Blocked(f"Subtask {item_key(stuck)} is blocked: {stuck['blocked_reason']}\n{failed.reason}") from failed
                question = asked = None
            elif asked is not None:
                last = next((h for h in reversed(item.get("history") or []) if h.get("kind") in ("planned", "replanned", "combined_review")), {})
                notes = last.get("notes") if last.get("decision") == "CHANGES" else None
                await self._plan(runs, user_id, item, team=team, members=members, thread_id=thread_id, message=integration_prompt(item, team, members, limit, parallel, notes=notes, limits=limits, asked=asked))
                asked = None
            stuck = await self._run_subtasks(runs, user_id, item, parallel=parallel, may_replan=replans < settings.max_replans)
            if stuck is not None:
                continue
            notes = await self._review_combined(runs, user_id, item["id"], reviewer=reviewer, seed=seed, home=parent_home)
            if notes is None:
                break
            if replans >= settings.max_replans:
                objection = f"{reviewer} asks for changes in the combined result:\n{notes}", notes
                break
            replans += 1
            await self._plan(runs, user_id, item, team=team, members=members, thread_id=thread_id, message=integration_prompt(item, team, members, limit, parallel, notes=notes, limits=limits))
        await self._finish(runs, user_id, item, await asyncio.to_thread(evidence.changed_files, seed, parent_home), objection=objection)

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
                merged = {h.get("subtask") for h in parent.get("history") or [] if h.get("kind") == "merged"}
                started = [child["id"] for child in running.values()]
                # An unmerged subtask can be done: the Gateway may stop between its approval and its merge.
                still_open = [c for c in children if c["status"] not in ("done", "cancelled") or (c["status"] == "done" and c["id"] not in merged and c.get("home_thread_id"))]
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
                    await self._block(user_id, child["id"], blocked[-1][1].reason, blocked[-1][1].waiting_on)
        except BaseException:
            for task in running:
                task.cancel()
            await asyncio.gather(*running, return_exceptions=True)
            raise
        if not blocked:
            return None
        if may_replan and all(exc.replan for _, exc in blocked):
            return await self.items.get(blocked[0][0]["id"], user_id=user_id)
        raise _Blocked("\n".join(f"Subtask {item_key(child)} is blocked: {exc.reason}" for child, exc in blocked), "subtask") from blocked[0][1]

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
        raise _Blocked("Its changes kept clashing with other subtasks in: " + ", ".join(conflicts[:20]), replan=True)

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
            # Reopen it first: a stop before the files move only repeats this step.
            notes = conflict_notes(conflicts, [rel for rel in conflicts if not (home / rel).is_file()])
            await self._set(user_id, child_id, {"kind": "merge_conflict", "files": conflicts[:200], "notes": notes[:6000]}, status="in_progress", phase="working", review_round=0)
            try:
                await await_drained(asyncio.to_thread(rebase_subtask, seed, home, parent_home, changed=changed, ahead=ahead, conflicts=conflicts))
            except evidence.SeedTooLargeError as exc:
                raise _Blocked(f"The merged files are too large to copy: {exc}") from exc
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
        replies, told = [], []
        for child in await self.items.list(user_id=user_id, parent_id=item_id, statuses=("done",)):
            work = next((h for h in reversed(child.get("history") or []) if h.get("kind") == "work"), {})
            replies.append(f"### {item_key(child)} {child['title']} (`{child['assignee']}`)\n{work.get('reply') or '(no reply)'}")
            told += [*(work.get("told") or []), *self._owner_notes(child)]
        told += self._owner_notes(item)
        reply = "Several agents did this item in parallel, one subtask each. Check that their results work together.\n\n" + "\n\n".join(replies)
        decision, notes, thread_id, run_id, extra = await self._review(runs, user_id, item, reviewer=reviewer, view=view, reply=reply, seed=seed, home=home, told=told, earlier=self._last_notes(item, "combined_review"))
        await self._set(user_id, item_id, {"kind": "combined_review", "agent": reviewer, "thread_id": thread_id, "run_id": run_id, "decision": decision, "notes": notes, **extra})
        if decision is None:
            raise _Blocked(f"The reviewer {reviewer} gave no verdict on the combined result. Read its thread, then start the item again.")
        return notes or "(no notes)" if decision == "CHANGES" else None

    @staticmethod
    def _open_question(item: Mapping[str, Any], subtasks: list[dict[str, Any]]) -> tuple[dict[str, Any] | None, str | None]:
        """The subtask and the question the lead stopped at, when no plan followed."""
        last = next((h for h in reversed(item.get("history") or []) if h.get("kind") in ("needs_user", "replanned")), None)
        if last is None or last["kind"] != "needs_user":
            return None, None
        return next(((s, last["question"]) for s in subtasks if s["id"] == last.get("subtask") and s["status"] == "blocked"), (None, None))

    async def _plan(self, runs: Any, user_id: str, item: dict[str, Any], *, team: Mapping[str, Any], members: list[Mapping[str, str]], thread_id: str, message: str, stuck: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        """Runs the lead and stores its plan; with ``stuck`` it replaces every open subtask.

        Returns all subtasks of the item in the order they run.
        """
        await self._set(user_id, item["id"], phase="replanning" if stuck else "planning")
        names, limit, parallel = {m["agent"] for m in members}, self.settings().max_subtasks, self.settings().max_parallel_subtasks > 1
        error, model = "", await self._model(user_id, team["lead_agent"], item)
        for attempt in (1, 2):
            status, stop_reason, run_id = await self._run(runs, thread_id=thread_id, message=message, recursion_limit=self.settings().reviewer_recursion_limit, step_role=READ_STEP, model=model)
            if status != "success":
                raise _Blocked(await self._ended("The lead's planning run", status, stop_reason, user_id=user_id, run_id=run_id))
            reply = final_text(await self._messages(runs, thread_id))
            needs = _NEEDS_USER.findall(reply) if stuck and not _SUBTASKS.search(reply) else []
            if needs:
                question = needs[-1].strip()[:2000]
                await self._set(user_id, item["id"], {"kind": "needs_user", "run_id": run_id, "subtask": stuck["id"], "key": item_key(stuck), "question": question})
                raise _Blocked(f"The lead needs you before it can plan again: {question}")
            try:
                plan = parse_subtasks(reply, names, limit, parallel=parallel)
            except ValueError as exc:
                error = str(exc)
                await self._set(user_id, item["id"], {"kind": "plan_rejected", "attempt": attempt, "run_id": run_id, "error": error})
                message = f"Your plan was rejected: {error}. Reply again with a valid ```subtasks block."
                continue
            replaced = [c for c in await self.items.list(user_id=user_id, parent_id=item["id"]) if c["status"] not in ("done", "cancelled")] if stuck else []
            added = await self.items.write_plan(
                item["id"],
                user_id=user_id,
                subtasks=[{**entry, "assignee_kind": "agent", "reviewer_agent": team.get("reviewer_agent")} for entry in plan],
                replaces=[c["id"] for c in replaced],
            )
            if added is None:
                raise _Blocked("The item was deleted.")
            entry = {"kind": "planned", "run_id": run_id, "subtasks": [{"id": c["id"], "key": item_key(c), "title": c["title"], "assignee": c["assignee"]} for c in added]}
            if stuck:
                entry.update(kind="replanned", key=item_key(stuck), reason=(stuck.get("blocked_reason") or "")[:1000], replaced=[item_key(c) for c in replaced])
            await self._set(user_id, item["id"], entry)
            return await self.items.list(user_id=user_id, parent_id=item["id"])
        raise _Blocked(f"The lead's plan was rejected twice: {error}")


def get_work_board_service(app: Any) -> WorkBoardService:
    service = getattr(app.state, "work_board", None)
    if service is None:
        service = WorkBoardService(app)
        app.state.work_board = service
    return service
