"""Lets the agent of an interactive chat propose work items to its owner.

The capability is bound to one owner and one conversation. It writes proposals
that wait for the owner's approval and reads the items of that conversation. It
starts, accepts and deletes nothing: only the owner does that, in the browser.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Mapping
from typing import Any

from app.gateway.auth_disabled import AUTH_SOURCE_AUTH_DISABLED, AUTH_SOURCE_SESSION
from app.gateway.work_board import ACCEPTANCE, APPROVAL, DEFAULT_AGENT, THREAD_ROLE_KEY, WorkBoardService, get_work_board_service, item_key
from vassilflow.agents.interaction_policy import RunInteractionMode, RunInteractionPolicy
from vassilflow.config.app_config import AppConfig, get_app_config
from vassilflow.persistence.thread_meta import THREAD_PROJECT_METADATA_KEY
from vassilflow.tools.work_items import DEFAULT_AGENT_ALIAS
from vassilflow.utils.time import now_iso

logger = logging.getLogger(__name__)

# Proposals of one conversation that may wait for the owner at the same time.
MAX_OPEN_PROPOSALS = 5
_MAX_GUIDE_AGENTS = 30
_MAX_CHECKED_ITEMS = 5
# Set on the request of a run that a host service or an extension started.
_HOST_RUN_MARKERS = ("run_origin", "private_workspace", "step_role", "harness_overlay", "coordination_grant_id", "coordination_execution_id")


def _line(text: str | None, limit: int) -> str:
    """User-written text on one bounded line."""
    flat = " ".join((text or "").split())
    return flat if len(flat) <= limit else flat[: limit - 1].rstrip() + "…"


def _clean(text: object, limit: int) -> str:
    return text.strip()[:limit] if isinstance(text, str) else ""


class _Refused(Exception):
    """A proposal the agent should correct."""


class WorkProposals:
    """The host side of ``propose_work`` and ``check_work`` for one run."""

    def __init__(self, service: WorkBoardService, *, user_id: str, thread_id: str, project_id: str | None, model: str | None, agents: list[Any], roles: Mapping[str, str], models: list[str]) -> None:
        self._service = service
        self._user_id = user_id
        self._thread_id = thread_id
        self._project_id = project_id
        self._model = model
        self._agents = {agent.name: agent for agent in agents}
        self._models = models
        self.guide = self._write_guide(agents, roles)

    def _write_guide(self, agents: list[Any], roles: Mapping[str, str]) -> str:
        settings = self._service.settings()
        lines = [
            f"At most {settings.max_subtasks} parts" + (f"; up to {settings.max_parallel_subtasks} of them run at the same time." if settings.max_parallel_subtasks > 1 else "; they run one after another."),
            "Agents of this user (their own descriptions):",
            f"- `{DEFAULT_AGENT_ALIAS}`: the standard assistant. It fits every part that no other agent is made for.",
        ]
        for agent in agents[:_MAX_GUIDE_AGENTS]:
            facts = [text for text in (_line(agent.description, 160), _line(roles.get(agent.name), 120), f"always runs on {agent.model}" if agent.model else "") if text]
            lines.append(f"- `{agent.name}`" + (f": {'; '.join(facts)}" if facts else ""))
        if len(agents) > _MAX_GUIDE_AGENTS:
            lines.append(f"- and {len(agents) - _MAX_GUIDE_AGENTS} more; ask the user for the name")
        if len(self._models) > 1:
            lines.append("Models: " + ", ".join(self._models) + ". Agents without a model of their own use the one of this conversation.")
        return "\n".join(lines)

    def _agent(self, name: object, what: str) -> str:
        wanted = _clean(name, 128).strip("`").lower() or DEFAULT_AGENT_ALIAS
        if wanted in (DEFAULT_AGENT_ALIAS, DEFAULT_AGENT):
            return DEFAULT_AGENT
        if wanted not in self._agents:
            raise _Refused(f"{what} names the agent {wanted}, which does not exist. Choose one of: {', '.join([DEFAULT_AGENT_ALIAS, *self._agents])}")
        return wanted

    def _parts(self, entries: object) -> list[dict[str, Any]]:
        limit = self._service.settings().max_subtasks
        if not isinstance(entries, list) or not entries:
            raise _Refused("Give at least one part")
        if len(entries) > limit:
            raise _Refused(f"At most {limit} parts are allowed, got {len(entries)}")
        parts = []
        for number, entry in enumerate(entries, 1):
            title, description = _clean(entry.get("title"), 300), _clean(entry.get("description"), 8000)
            if not title or not description:
                raise _Refused(f"Part {number} needs a title and a description")
            agent, model, after = self._agent(entry.get("agent"), f"Part {number}"), _clean(entry.get("model"), 128) or None, entry.get("after")
            if model and model not in self._models:
                raise _Refused(f"Part {number} names the model {model}, which is not configured. Choose one of: {', '.join(self._models)}")
            own = getattr(self._agents.get(agent), "model", None)
            if model and own and own != model:
                raise _Refused(f"Part {number}: the agent {agent} always runs on {own}. Choose another agent, or leave out the model")
            if after is not None and (not isinstance(after, list) or any(type(n) is not int or not 1 <= n < number for n in after)):
                raise _Refused(f"Part {number}: `after` must be a list with the numbers of earlier parts")
            parts.append({"title": title, "description": description, "assignee_kind": "agent", "assignee": agent, "model_name": None if own else model, "after": None if after is None else sorted(set(after))})
        return parts

    async def propose(self, request: dict[str, Any]) -> dict[str, Any]:
        try:
            return await self._propose(request)
        except _Refused as exc:
            return {"error": str(exc)}

    async def _propose(self, request: Mapping[str, Any]) -> dict[str, Any]:
        title, goal = _clean(request.get("title"), 300), _clean(request.get("goal"), 20000)
        if not title or not goal:
            raise _Refused("Give a title and the goal")
        parts = self._parts(request.get("parts"))
        reviewer = self._agent(request.get("reviewer"), "The reviewer") if self._service.settings().max_review_rounds > 0 else None
        fields: dict[str, Any] = {"title": title, "description": goal, "reviewer_agent": reviewer, "assignee_kind": "agent", "model_name": self._model}
        if len(parts) == 1:
            # One part needs no plan around it: the item is the part.
            [part] = parts
            if part["description"] != goal:
                fields["description"] = f"{goal}\n\n{part['description']}"
            fields.update(assignee=part["assignee"], model_name=part["model_name"] or self._model)
            subtasks = []
        else:
            fields["assignee"] = DEFAULT_AGENT
            subtasks = [{**part, "reviewer_agent": reviewer} for part in parts]
        items, waiting = self._service.items, await self._open()
        revises = _clean(request.get("revises"), 32)
        if revises:
            item = next((i for i in waiting if item_key(i).lower() == revises.lower()), None)
            if item is None:
                raise _Refused(f"No proposal {revises} of this conversation waits for approval. " + (f"These do: {', '.join(map(item_key, waiting))}" if waiting else "Propose it as new work"))
            replaced = [child["id"] for child in await items.list(user_id=self._user_id, parent_id=item["id"])]
            written = await items.write_plan(item["id"], user_id=self._user_id, subtasks=subtasks, replaces=replaced, forget=True, parent_fields=fields, waiting_on=APPROVAL)
            if written is None:
                raise _Refused(f"{revises} no longer waits for approval")
            await items.append_history(item["id"], user_id=self._user_id, entry={"kind": "proposed", "revised": True})
        elif len(waiting) >= MAX_OPEN_PROPOSALS:
            raise _Refused(f"{len(waiting)} proposals of this conversation already wait for the user: {', '.join(map(item_key, waiting))}. Revise one of them, or let the user decide first")
        else:
            item = await items.create(
                user_id=self._user_id,
                **fields,
                subtasks=subtasks,
                project_id=self._project_id,
                source_thread_id=self._thread_id,
                status="blocked",
                waiting_on=APPROVAL,
                history=[{"at": now_iso(), "kind": "proposed"}],
            )
        return {
            "work_item": {"id": item["id"], "key": item_key(item), "title": title},
            "state": "waits for the user's approval on the card; nothing has started",
        }

    async def _open(self) -> list[dict[str, Any]]:
        blocked = await self._service.items.list(user_id=self._user_id, source_thread_id=self._thread_id, top_level=True, statuses=("blocked",))
        return [item for item in blocked if item.get("waiting_on") == APPROVAL]

    async def check(self) -> dict[str, Any]:
        rows = await self._service.items.list(user_id=self._user_id, source_thread_id=self._thread_id, top_level=True)
        newest = sorted(rows, key=lambda item: item["number"], reverse=True)
        views = []
        for item in newest[:_MAX_CHECKED_ITEMS]:
            parts = await self._service.items.list(user_id=self._user_id, parent_id=item["id"])
            views.append({**_state(item), **({"parts": [_state(part) for part in parts if part["status"] != "cancelled"]} if parts else {})})
        return {"work_items": views, **({"older": len(newest) - _MAX_CHECKED_ITEMS} if len(newest) > _MAX_CHECKED_ITEMS else {})}


_STATES = {"backlog": "not started", "todo": "not started", "in_progress": "agents are working", "in_review": "in review", "done": "done", "cancelled": "dropped"}
_WAITS = {APPROVAL: "waits for the user's approval", ACCEPTANCE: "the result waits for the user to accept it", "subtask": "a part waits for the user"}


def _state(item: Mapping[str, Any]) -> dict[str, Any]:
    history = item.get("history") or []
    review = next((h for h in reversed(history) if h.get("kind") in ("review", "combined_review")), None)
    attempts = sum(1 for h in history if h.get("kind") == "work")
    agent = DEFAULT_AGENT_ALIAS if item.get("assignee") == DEFAULT_AGENT else item.get("assignee")
    return {
        "key": item_key(item),
        "title": item["title"],
        "state": _WAITS.get(item.get("waiting_on") or "", "waits for the user") if item["status"] == "blocked" else _STATES.get(item["status"], item["status"]),
        **({"agent": agent} if item.get("assignee_kind") == "agent" else {}),
        **({"attempts": attempts} if attempts else {}),
        **({"last_review": {"decision": review.get("decision"), "notes": _line(review.get("notes"), 600)}} if review else {}),
        **({"reason": _line(item["blocked_reason"], 600)} if item.get("blocked_reason") else {}),
    }


async def prepare_work_capability(request: Any, *, user: Any, thread_id: str, agent_name: str | None, model_name: str | None, interaction_policy: RunInteractionPolicy, app_config: AppConfig) -> WorkProposals | None:
    """The capability for this run, or None when the chat may not propose work.

    A channel cannot show the card, a board step or a background worker must not
    create more work, and nobody watches an unattended run.
    """
    state = request.state
    if not app_config.work_board.enabled or interaction_policy.mode is not RunInteractionMode.INTERACTIVE or user is None:
        return None
    if getattr(state, "auth_source", None) not in (AUTH_SOURCE_SESSION, AUTH_SOURCE_AUTH_DISABLED) or any(getattr(state, name, None) for name in _HOST_RUN_MARKERS):
        return None
    auth = getattr(state, "auth", None)
    if auth is None or not auth.has_permission("runs", "create"):
        return None
    service, user_id = get_work_board_service(request.app), str(user.id)
    # Starting an item needs the local sandbox, so a proposal elsewhere would lead nowhere.
    if service.items is None or not get_app_config().sandbox.use.endswith("LocalSandboxProvider"):
        return None
    thread = await request.app.state.thread_store.get(thread_id, user_id=user_id)
    metadata = (thread or {}).get("metadata") or {}
    if thread is None or thread.get("user_id") != user_id or {THREAD_ROLE_KEY, "harness_search_role", "vassilflow_sidecar"} & set(metadata):
        return None
    from vassilflow.persistence.agents import get_agent_store

    agents = await asyncio.to_thread(get_agent_store().list, user_id=user_id)
    roles: dict[str, str] = {}
    for team in await service.teams.list(user_id=user_id) if service.teams is not None else []:
        for member in team["members"]:
            if member.get("role"):
                roles.setdefault(member["agent"], f"role in the team {team['name']}: {member['role']}")
    model = model_name or next((agent.model for agent in agents if agent.name == agent_name), None)
    return WorkProposals(service, user_id=user_id, thread_id=thread_id, project_id=metadata.get(THREAD_PROJECT_METADATA_KEY), model=model, agents=agents, roles=roles, models=[entry.name for entry in app_config.models])
