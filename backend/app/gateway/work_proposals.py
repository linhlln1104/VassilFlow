"""Lets the agent of an interactive chat propose work items to its owner.

The capability is bound to one owner and one conversation. It writes proposals
that wait for the owner's approval, reads the items of that conversation and
hands the owner's own messages to them. It approves, accepts and deletes
nothing: only the owner does that, in the browser.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Mapping
from typing import Any

from app.gateway.auth_disabled import AUTH_SOURCE_AUTH_DISABLED, AUTH_SOURCE_SESSION
from app.gateway.work_board import ACCEPTANCE, APPROVAL, DEFAULT_AGENT, ITEMS, THREAD_ROLE_KEY, BoardError, WorkBoardService, get_work_board_service, item_key, proposal_digest
from vassilflow.agents.interaction_policy import RunInteractionMode, RunInteractionPolicy
from vassilflow.config.app_config import AppConfig, get_app_config
from vassilflow.persistence.thread_meta import THREAD_PROJECT_METADATA_KEY
from vassilflow.tools.work_items import DEFAULT_AGENT_ALIAS
from vassilflow.utils.time import now_iso

logger = logging.getLogger(__name__)

# Proposals of one conversation that may wait for the owner at the same time.
MAX_OPEN_PROPOSALS = 5
_MAX_GUIDE_AGENTS = 30
_MAX_GUIDE_TEAMS = 10
_MAX_CHECKED_ITEMS = 5
_MAX_TOLD = 8000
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

    def __init__(self, service: WorkBoardService, *, user_id: str, thread_id: str, project_id: str | None, model: str | None, agents: list[Any], teams: list[dict[str, Any]], models: list[str], runs: Any = None) -> None:
        self._service = service
        self._user_id = user_id
        self._thread_id = thread_id
        self._project_id = project_id
        self._model = model
        self._agents = {agent.name: agent for agent in agents}
        self._teams = teams
        self._models = models
        self._runs = runs
        self.guide = self._write_guide(agents)

    def _write_guide(self, agents: list[Any]) -> str:
        settings, roles = self._service.settings(), {}
        for team in self._teams:
            for member in team["members"]:
                if member.get("role"):
                    roles.setdefault(member["agent"], f"role in the team {team['name']}: {member['role']}")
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
        if self._teams:
            lines.append("Teams of this user:")
        for team in self._teams[:_MAX_GUIDE_TEAMS]:
            members = ", ".join(f"`{m['agent']}`" + (f" ({_line(m['role'], 80)})" if m.get("role") else "") for m in team["members"])
            facts = [text for text in (_line(team.get("description"), 160), f"lead `{team['lead_agent']}`", f"members {members}" if members else "") if text]
            lines.append(f"- {_line(team['name'], 128)}: {'; '.join(facts)}")
        if len(self._teams) > _MAX_GUIDE_TEAMS:
            lines.append(f"- and {len(self._teams) - _MAX_GUIDE_TEAMS} more; ask the user for the name")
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

    def _team(self, request: Mapping[str, Any]) -> dict[str, Any] | None:
        """The team that gets the whole work, or None when the proposal has parts."""
        wanted = " ".join(_clean(request.get("team"), 128).strip("`").split()).casefold()
        if not wanted:
            return None
        team = next((team for team in self._teams if wanted in (" ".join(team["name"].split()).casefold(), team["id"].casefold())), None)
        if team is None:
            raise _Refused(f"The team {_clean(request.get('team'), 128)} does not exist. " + (f"Choose one of: {', '.join(team['name'] for team in self._teams)}" if self._teams else "The user has no teams; give parts instead"))
        if request.get("parts"):
            raise _Refused("Give either a team or parts. The lead of a team makes the parts, so leave them out and write what matters for them into the goal")
        reviewer = _clean(request.get("reviewer"), 128).strip("`").lower()
        if reviewer and reviewer != (team.get("reviewer_agent") or "").lower():
            raise _Refused(f"The team {team['name']} has its own reviewer. Leave out `reviewer`")
        return team

    def _parts(self, entries: object) -> list[dict[str, Any]]:
        limit = self._service.settings().max_subtasks
        if not isinstance(entries, list) or not entries:
            raise _Refused("Give at least one part" + (", or a team" if self._teams else ""))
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

    async def _builds_on(self, request: Mapping[str, Any], revised: Mapping[str, Any] | None) -> list[str] | None:
        """The IDs of the items that the work needs, as the agent states them.

        The host never guesses this from the text. While other work of the
        conversation is unfinished it asks back when the agent leaves it out.
        """
        rows = {item_key(i).lower(): i for i in await self._service.items.list(user_id=self._user_id, source_thread_id=self._thread_id, top_level=True) if i["status"] != "cancelled" and i["id"] != (revised or {}).get("id")}
        wanted = request.get("builds_on")
        if wanted is None:
            unfinished = [item_key(i) for i in rows.values() if i["status"] != "done"]
            if not unfinished or (revised or {}).get("depends_on") is not None:
                return (revised or {}).get("depends_on")
            raise _Refused(
                f'Work of this conversation is not finished: {", ".join(unfinished)}. Say in `builds_on` which of it this proposal needs, for example ["{unfinished[0]}"], or [] when it needs none of it. '
                "If the user only adds something to one of these items, use `tell_work` instead"
            )
        keys = [_clean(key, 32).lower() for key in wanted] if isinstance(wanted, list) else [""]
        if unknown := [key for key in keys if key not in rows]:
            raise _Refused(
                f"`builds_on` names {', '.join(unknown) or 'nothing'}. It takes a list with the keys of whole items from this conversation" + (f": {', '.join(item_key(i) for i in rows.values())}" if rows else ", and there are none")
            )
        found = list(dict.fromkeys(rows[key]["id"] for key in keys))
        for base in found if revised else ():
            if await self._service.builds_on(self._user_id, base, revised["id"]):
                raise _Refused(f"`builds_on` makes a circle: one of these items already waits for {item_key(revised)}")
        return found

    async def propose(self, request: dict[str, Any]) -> dict[str, Any]:
        try:
            return await self._propose(request)
        except _Refused as exc:
            return {"error": str(exc)}

    async def _propose(self, request: Mapping[str, Any]) -> dict[str, Any]:
        title, goal = _clean(request.get("title"), 300), _clean(request.get("goal"), 20000)
        if not title or not goal:
            raise _Refused("Give a title and the goal")
        team = self._team(request)
        parts = [] if team else self._parts(request.get("parts"))
        # A team item keeps the default agent for the case that the owner gives the work to one agent instead.
        reviewer = self._agent(None if team else request.get("reviewer"), "The reviewer") if self._service.settings().max_review_rounds > 0 else None
        fields: dict[str, Any] = {"title": title, "description": goal, "reviewer_agent": reviewer, "assignee_kind": "agent", "model_name": self._model}
        if team:
            fields.update(assignee_kind="team", assignee=team["id"])
            subtasks = []
        elif len(parts) == 1:
            # One part needs no plan around it: the item is the part.
            [part] = parts
            if part["description"] != goal:
                fields["description"] = f"{goal}\n\n{part['description']}"
            fields.update(assignee=part["assignee"], model_name=part["model_name"] or self._model)
            subtasks = []
        else:
            fields["assignee"] = DEFAULT_AGENT
            subtasks = [{**part, "reviewer_agent": reviewer} for part in parts]
        digest = proposal_digest(fields["description"], subtasks)
        items, waiting = self._service.items, await self._open()
        revises = _clean(request.get("revises"), 32)
        if revises:
            item = next((i for i in waiting if item_key(i).lower() == revises.lower()), None)
            if item is None:
                raise _Refused(f"No proposal {revises} of this conversation waits for approval. " + (f"These do: {', '.join(map(item_key, waiting))}" if waiting else "Propose it as new work"))
            fields["depends_on"] = await self._builds_on(request, item)
            replaced = [child["id"] for child in await items.list(user_id=self._user_id, parent_id=item["id"])]
            written = await items.write_plan(item["id"], user_id=self._user_id, subtasks=subtasks, replaces=replaced, forget=True, parent_fields=fields, waiting_on=APPROVAL)
            if written is None:
                raise _Refused(f"{revises} no longer waits for approval")
            await items.append_history(item["id"], user_id=self._user_id, entry={"kind": "proposed", "revised": True, "digest": digest})
        elif len(waiting) >= MAX_OPEN_PROPOSALS:
            raise _Refused(f"{len(waiting)} proposals of this conversation already wait for the user: {', '.join(map(item_key, waiting))}. Revise one of them, or let the user decide first")
        else:
            fields["depends_on"] = await self._builds_on(request, None)
            item = await items.create(
                user_id=self._user_id,
                **fields,
                subtasks=subtasks,
                project_id=self._project_id,
                source_thread_id=self._thread_id,
                status="blocked",
                waiting_on=APPROVAL,
                history=[{"at": now_iso(), "kind": "proposed", "digest": digest}],
            )
        return {
            "work_item": {"id": item["id"], "key": item_key(item), "title": title},
            "state": "waits for the user's approval on the card; nothing has started"
            + (f". Once approved it starts by itself when {', '.join(waits)} is accepted" if (waits := await self._service.unfinished_bases(self._user_id, fields)) else ""),
        }

    async def tell(self, request: dict[str, Any]) -> dict[str, Any]:
        """Hands the owner's own messages to one of this conversation's items."""
        key, said = _clean(request.get("key"), 32), [text for text in map(str.strip, request.get("said") or []) if text]
        rows = await self._service.items.list(user_id=self._user_id, source_thread_id=self._thread_id, top_level=True)
        item = next((i for i in rows if item_key(i).lower() == key.lower()), None)
        if item is None:
            return {"error": f"No work item {key} came from this conversation. " + (f"These did: {', '.join(item_key(i) for i in sorted(rows, key=lambda i: -i['number'])[:_MAX_CHECKED_ITEMS])}" if rows else "Propose it as new work")}
        if not said:
            return {"error": "The user has written nothing here that could be handed on"}
        if self._runs is None:
            return {"error": "This session cannot reach running work. The user can write it on the card"}
        context = _line(_clean(request.get("context"), 4000), 600)
        words = "\n\n".join(said)[:_MAX_TOLD]
        notes = words + (f"\n\n(The agent of the chat explains, not the owner: {context})" if context else "")
        try:
            told, how = await self._service.tell(self._runs, user_id=self._user_id, item_id=item["id"], notes=notes, said=words if context else None)
        except BoardError as exc:
            hint = {APPROVAL: "Change the proposal with propose_work and `revises`"}.get(item.get("waiting_on") or "", "")
            if item["status"] in ("done", "cancelled"):
                hint = "Propose the change as new work with propose_work; its agents start from the files of this conversation"
            return {"error": f"{exc.detail}. {hint}".rstrip(". ") + "."}
        if how == "running" and await self._service.items.list(user_id=self._user_id, parent_id=told["id"]):
            how = "planning"
        return {"work_item": {"id": told["id"], "key": item_key(told), "title": told["title"]}, "state": _TOLD[how]}

    async def _open(self) -> list[dict[str, Any]]:
        blocked = await self._service.items.list(user_id=self._user_id, source_thread_id=self._thread_id, top_level=True, statuses=("blocked",))
        return [item for item in blocked if item.get("waiting_on") == APPROVAL]

    async def check(self) -> dict[str, Any]:
        rows = await self._service.items.list(user_id=self._user_id, source_thread_id=self._thread_id, top_level=True)
        newest = sorted(rows, key=lambda item: item["number"], reverse=True)
        views, teams = [], {team["id"]: team["name"] for team in self._teams}
        for item in newest[:_MAX_CHECKED_ITEMS]:
            parts = await self._service.items.list(user_id=self._user_id, parent_id=item["id"])
            views.append({**_state(item), **({"team": teams[item["assignee"]]} if item.get("assignee") in teams else {}), **({"parts": [_state(part) for part in parts if part["status"] != "cancelled"]} if parts else {})})
        return {"work_items": views, **({"older": len(newest) - _MAX_CHECKED_ITEMS} if len(newest) > _MAX_CHECKED_ITEMS else {})}


_TOLD = {
    "running": "the agents have the user's words; the step that runs right now is finished first",
    "planning": "the lead of the agents reads the user's words now and changes the plan, while the parts that run go on",
    "not_started": "the agents read the user's words when the user starts the item; it does not run now",
    "waits": "the agents read the user's words when the item starts, which happens by itself once the items it waits for are accepted",
    "sent_back": "the result went back to the agents with the user's words and is worked on again",
    "resumed": "the stopped item goes on with the user's words",
}
_STATES = {"backlog": "not started", "todo": "not started", "in_progress": "agents are working", "in_review": "in review", "done": "done", "cancelled": "dropped"}
_WAITS = {APPROVAL: "waits for the user's approval", ACCEPTANCE: "the result waits for the user to accept it", "subtask": "a part waits for the user", ITEMS: "waits for other items and starts by itself once the user accepts them"}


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
    teams = await service.teams.list(user_id=user_id) if service.teams is not None else []
    model = model_name or next((agent.model for agent in agents if agent.name == agent_name), None)
    host = getattr(request.app.state, "agent_runs_host", None)
    runs = host.bind(request) if host is not None else None
    return WorkProposals(service, user_id=user_id, thread_id=thread_id, project_id=metadata.get(THREAD_PROJECT_METADATA_KEY), model=model, agents=agents, teams=teams, models=[entry.name for entry in app_config.models], runs=runs)
