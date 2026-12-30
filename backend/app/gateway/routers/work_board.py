"""The work board, agent teams, the agent roster and the inbox.

Every route needs ``work_board.enabled``. Items and teams belong to the caller.
Starting an item runs the caller's own agents on board threads; see
``app.gateway.work_board`` for the work and review loop, and for what the owner
decides: to approve a proposal, and to accept, send back or drop a result.
"""

from __future__ import annotations

import asyncio
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from app.gateway.authz import require_permission
from app.gateway.conversation_delivery import DeliveryConflictError
from app.gateway.deps import get_config
from app.gateway.work_board import ACCEPTANCE, APPROVAL, DEFAULT_AGENT, ITEMS, THREAD_ROLE_KEY, BoardError, can_take, get_work_board_service, item_key
from app.gateway.work_follow import FOLLOWS, link_view
from vassilflow.config.app_config import AppConfig
from vassilflow.utils.thread_id import ThreadId

router = APIRouter(prefix="/api/work", tags=["work-board"])

Status = Literal["backlog", "todo", "in_progress", "in_review", "blocked", "done", "cancelled"]
# Columns a person may move a card into; the others belong to the board service.
ManualStatus = Literal["backlog", "todo", "done", "cancelled"]
Priority = Literal["urgent", "high", "medium", "low"]
AssigneeKind = Literal["agent", "team", "user"]
# Most recent chats the inbox looks through for one that waits on the user.
_INBOX_THREADS = 200
# On a chat: the run whose question its owner took out of the inbox. A later question has another run, so it shows.
INBOX_HIDDEN_RUN_KEY = "work_inbox_hidden_run"
_ACTIVE_PHASES = ("queued", "starting", "working", "checking", "reviewing", "planning", "replanning")


class FollowRequest(BaseModel):
    item_id: str = Field(..., max_length=64, description="A finished item of the caller")
    points: list[str] = Field(default_factory=list, max_length=100, description="IDs from `left` of that item that the new item takes over; its description says what to do")


class ItemCreateRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=300)
    description: str = Field(default="", max_length=20000)
    project_id: str | None = Field(default=None, max_length=64)
    status: Literal["backlog", "todo"] = "todo"
    priority: Priority = "medium"
    assignee_kind: AssigneeKind | None = None
    assignee: str | None = Field(default=None, max_length=128)
    reviewer_agent: str | None = Field(default=None, max_length=128)
    source_thread_id: str | None = Field(default=None, max_length=128, description="Thread whose files the item starts from. They are copied; an accepted result goes back there")
    acceptance: bool = Field(default=True, description="The finished result waits for the owner before the item counts as done")
    model_name: str | None = Field(default=None, max_length=128, description="Model for the item's agents that name none of their own")
    follows: FollowRequest | None = Field(default=None, description="The finished item that this one goes on with. Its chat, or else its session, gives the files, so source_thread_id must be left out; it joins that item's project")


class ItemUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=300)
    description: str | None = Field(default=None, max_length=20000)
    project_id: str | None = Field(default=None, max_length=64)
    status: ManualStatus | None = None
    priority: Priority | None = None
    position: float | None = None
    assignee_kind: AssigneeKind | None = None
    assignee: str | None = Field(default=None, max_length=128)
    reviewer_agent: str | None = Field(default=None, max_length=128)
    source_thread_id: str | None = Field(default=None, max_length=128)
    acceptance: bool | None = None
    model_name: str | None = Field(default=None, max_length=128)


class HideChatRequest(BaseModel):
    run_id: str | None = Field(..., max_length=64, description="`run_id` of the inbox entry to leave out until the chat asks again; null shows it again")


class StartRequest(BaseModel):
    acceptance: bool | None = Field(default=None, description="Set in the same step whether the result waits for the owner; false lets it in once the reviewer approves")
    after: list[str] | None = Field(default=None, max_length=20, description="IDs of unfinished items of the same conversation. The item waits and starts by itself once all of them are accepted; [] starts it now")


class AcceptRequest(BaseModel):
    keep_both: bool = Field(default=False, description="Save files that the owner changed too in outputs/<key>/ of the conversation, next to the owner's versions")


class RedoRequest(BaseModel):
    notes: str = Field(..., min_length=1, max_length=8000)


class TeamMember(BaseModel):
    agent: str = Field(..., min_length=1, max_length=128)
    role: str = Field(default="", max_length=300)


class TeamRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)
    description: str = Field(default="", max_length=4000)
    lead_agent: str = Field(..., min_length=1, max_length=128)
    reviewer_agent: str | None = Field(default=None, max_length=128)
    members: list[TeamMember] = Field(default_factory=list, max_length=20)


class TeamUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=128)
    description: str | None = Field(default=None, max_length=4000)
    lead_agent: str | None = Field(default=None, min_length=1, max_length=128)
    reviewer_agent: str | None = Field(default=None, max_length=128)
    members: list[TeamMember] | None = Field(default=None, max_length=20)


def _enabled(config: AppConfig) -> None:
    if not config.work_board.enabled:
        raise HTTPException(status_code=404, detail="The work board is disabled; set work_board.enabled in config.yaml")


def _user_id(request: Request) -> str:
    user = getattr(request.state, "user", None)
    if user is None:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return str(user.id)


def _repo(request: Request, name: str) -> Any:
    repo = getattr(request.app.state, name, None)
    if repo is None:
        raise HTTPException(status_code=503, detail="The work board needs a database")
    return repo


def _view(item: dict[str, Any], service: Any, others: dict[str, dict[str, Any]] | None = None) -> dict[str, Any]:
    """An item for the web app; ``others`` are the items that it is linked to and that still exist."""
    if item.get("parent_id") is None:
        own = {"running": service.is_running(item["id"]), **link_view(item, others)}
    else:
        own = {"running": None, "can_take": can_take(item) and not service.is_running(item["parent_id"])}
    return {**item, "key": item_key(item), "acceptance": item.get("acceptance") is not False, **own}


async def _answer(item: dict[str, Any], service: Any, user_id: str) -> dict[str, Any]:
    """The view of one item after an action, with its links as they stand."""
    return _view(item, service, await service.linked(user_id, [item]) if item.get("parent_id") is None else None)


def _threads(item: dict[str, Any]) -> set[str]:
    """The item's home thread and every review thread, so runs you start there count too."""
    return {t for t in (item.get("home_thread_id"), *(h.get("thread_id") for h in item.get("history") or [])) if t}


async def _runs_by_thread(request: Request, user_id: str, items: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    run_store = getattr(request.app.state, "run_store", None)
    threads = {thread for item in items for thread in _threads(item)}
    if not threads or not hasattr(run_store, "thread_usage"):
        return {}
    return await run_store.thread_usage(threads, user_id=user_id)


def _usage(items: list[dict[str, Any]], runs: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    """Runs and tokens of ``items`` per model; a run counts for the model it was started with."""
    models: dict[str | None, dict[str, Any]] = {}
    for thread in {thread for item in items for thread in _threads(item)}:
        for run in runs.get(thread, ()):
            entry = models.setdefault(run["model"], {"model": run["model"], "runs": 0, "total_tokens": 0})
            entry["runs"] += 1
            entry["total_tokens"] += run["total_tokens"]
    rows = sorted(models.values(), key=lambda row: (-row["total_tokens"], row["model"] or ""))
    return {"runs": sum(row["runs"] for row in rows), "total_tokens": sum(row["total_tokens"] for row in rows), "models": rows}


async def _agent_names(user_id: str) -> set[str]:
    from vassilflow.persistence.agents import get_agent_store

    agents = await asyncio.to_thread(get_agent_store().list, user_id=user_id)
    return {agent.name for agent in agents}


async def _check_assignment(request: Request, user_id: str, kind: str | None, assignee: str | None, reviewer: str | None) -> tuple[str | None, str | None, str | None]:
    if kind is None:
        return None, None, reviewer.lower() if reviewer else None
    if not assignee:
        raise HTTPException(status_code=422, detail="Name the assignee")
    names = await _agent_names(user_id) | {DEFAULT_AGENT}
    if reviewer and reviewer.lower() not in names:
        raise HTTPException(status_code=422, detail=f"Agent {reviewer} does not exist")
    if kind == "agent" and assignee.lower() not in names:
        raise HTTPException(status_code=422, detail=f"Agent {assignee} does not exist")
    if kind == "team" and await _repo(request, "agent_team_repo").get(assignee, user_id=user_id) is None:
        raise HTTPException(status_code=422, detail="Team not found")
    if kind == "user" and assignee != user_id:
        raise HTTPException(status_code=422, detail="Items can only be assigned to yourself")
    return kind, assignee.lower() if kind == "agent" else assignee, reviewer.lower() if reviewer else None


def _check_model(config: AppConfig, name: str | None) -> None:
    if name and config.get_model_config(name) is None:
        raise HTTPException(status_code=422, detail=f"Model {name} is not configured")


async def _check_source(request: Request, user_id: str, thread_id: str | None) -> None:
    if thread_id and not await request.app.state.thread_store.check_access(thread_id, user_id, require_existing=True):
        raise HTTPException(status_code=404, detail="Source thread not found")


def _board_error(exc: BoardError) -> HTTPException:
    return HTTPException(status_code=exc.status_code, detail=exc.detail)


# -- items -------------------------------------------------------------------


@router.get("/items", summary="List the caller's work items")
@require_permission("runs", "read")
async def list_items(request: Request, project_id: str | None = None, config: AppConfig = Depends(get_config)) -> dict[str, Any]:
    _enabled(config)
    service = get_work_board_service(request.app)
    await service.sweep()
    user_id = _user_id(request)
    items = await _repo(request, "work_item_repo").list(user_id=user_id, project_id=project_id)
    runs = await _runs_by_thread(request, user_id, items)
    subtasks: dict[str, list[dict[str, Any]]] = {}
    for item in items:
        if item.get("parent_id"):
            subtasks.setdefault(item["parent_id"], []).append(item)
    # The whole board is read already; one project's items can be linked to another's.
    others = {item["id"]: item for item in items} if project_id is None else await service.linked(user_id, items)
    views = [{**_view(item, service, others), "usage": _usage([item, *subtasks.get(item["id"], ())], runs)} for item in items]
    working = {item["assignee"] for item in items if item.get("assignee_kind") == "agent" and item.get("phase") in _ACTIVE_PHASES}
    return {"items": views, "agents_working": len(working)}


@router.post("/items", status_code=201, summary="Create a work item")
@require_permission("runs", "create")
async def create_item(body: ItemCreateRequest, request: Request, config: AppConfig = Depends(get_config)) -> dict[str, Any]:
    _enabled(config)
    user_id = _user_id(request)
    if body.follows and body.source_thread_id:
        raise HTTPException(status_code=422, detail="An item that follows another starts from that item's files; leave out source_thread_id")
    kind, assignee, reviewer = await _check_assignment(request, user_id, body.assignee_kind, body.assignee, body.reviewer_agent)
    await _check_source(request, user_id, body.source_thread_id)
    _check_model(config, body.model_name)
    repo, service = _repo(request, "work_item_repo"), get_work_board_service(request.app)
    fields = {
        "title": body.title,
        "description": body.description,
        "project_id": body.project_id,
        "status": body.status,
        "priority": body.priority,
        "assignee_kind": kind,
        "assignee": assignee,
        "reviewer_agent": reviewer,
        "acceptance": body.acceptance,
        "model_name": body.model_name,
    }
    if body.follows is None:
        return _view(await repo.create(user_id=user_id, **fields, source_thread_id=body.source_thread_id), service)
    try:
        return await _answer(await service.follow(user_id=user_id, item_id=body.follows.item_id, points=body.follows.points, **fields), service, user_id)
    except BoardError as exc:
        raise _board_error(exc) from exc


@router.get("/items/{item_id}", summary="Read a work item with its subtasks")
@require_permission("runs", "read")
async def get_item(item_id: str, request: Request, config: AppConfig = Depends(get_config)) -> dict[str, Any]:
    _enabled(config)
    user_id = _user_id(request)
    repo = _repo(request, "work_item_repo")
    item = await repo.get(item_id, user_id=user_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Work item not found")
    service = get_work_board_service(request.app)
    children = await repo.list(user_id=user_id, parent_id=item_id)
    runs = await _runs_by_thread(request, user_id, [item, *children])
    by_id = {run["run_id"]: run for rows in runs.values() for run in rows}

    async def model_of(row: dict[str, Any]) -> str | None:
        """The model the assignee runs on; a team's is the lead's."""
        agent = row.get("assignee") if row.get("assignee_kind") == "agent" else None
        if row.get("assignee_kind") == "team":
            team = await _repo(request, "agent_team_repo").get(row["assignee"], user_id=user_id)
            agent = team["lead_agent"] if team else None
        if agent is None:
            return None
        default = config.models[0].name if config.models else None
        return await service.own_model(user_id, agent) or row.get("model_name") or item.get("model_name") or default

    others = await service.linked(user_id, [item])

    async def detail(row: dict[str, Any], counted: list[dict[str, Any]]) -> dict[str, Any]:
        history = [{**entry, "model": run["model"], "total_tokens": run["total_tokens"]} if (run := by_id.get(entry.get("run_id"))) else entry for entry in row.get("history") or []]
        return {**_view(row, service, others), "history": history, "usage": _usage(counted, runs), "assignee_model": await model_of(row)}

    could = [{"id": other["id"], "key": item_key(other), "title": other["title"]} for other in await service.could_wait_for(user_id, item)]
    return {**await detail(item, [item, *children]), "could_wait_for": could, "subtasks": [await detail(child, [child]) for child in children]}


@router.patch("/items/{item_id}", summary="Edit a work item or move it between manual columns")
@require_permission("runs", "create")
async def update_item(item_id: str, body: ItemUpdateRequest, request: Request, config: AppConfig = Depends(get_config)) -> dict[str, Any]:
    _enabled(config)
    user_id = _user_id(request)
    repo = _repo(request, "work_item_repo")
    service = get_work_board_service(request.app)
    item = await repo.get(item_id, user_id=user_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Work item not found")
    changes = body.model_dump(exclude_unset=True)
    if (service.is_running(item_id) or service.is_running(item.get("parent_id") or "")) and set(changes) - {"position", "priority"}:
        raise HTTPException(status_code=409, detail="Stop the item before editing it")
    if item["status"] in ("in_progress", "in_review") and "status" in changes and item.get("phase"):
        raise HTTPException(status_code=409, detail="Stop the item before moving it")
    waits = item.get("waiting_on") if item["status"] == "blocked" else None
    if "status" in changes and waits == ACCEPTANCE:
        raise HTTPException(status_code=409, detail="The result of this item waits for you: accept it, send it back or drop it")
    if changes.get("status") == "done" and waits in (APPROVAL, ITEMS):
        raise HTTPException(status_code=409, detail="Nothing has run for this proposal yet")
    _check_model(config, changes.get("model_name"))
    if changes.get("project_id", item.get("project_id")) != item.get("project_id") and any(entry.get("kind") == FOLLOWS for entry in item.get("history") or []):
        raise HTTPException(status_code=409, detail="This item goes on from another one, so it stays in that item's project")
    if {"assignee_kind", "assignee", "reviewer_agent"} & set(changes):
        if item.get("home_thread_id") and ({"assignee_kind", "assignee"} & set(changes)):
            raise HTTPException(status_code=409, detail="This item already has a workspace bound to its assignee; create a new item to reassign it")
        kind, assignee, reviewer = await _check_assignment(
            request,
            user_id,
            changes.get("assignee_kind", item.get("assignee_kind")),
            changes.get("assignee", item.get("assignee")),
            changes.get("reviewer_agent", item.get("reviewer_agent")),
        )
        changes.update(assignee_kind=kind, assignee=assignee, reviewer_agent=reviewer)
    if "source_thread_id" in changes:
        if item.get("home_thread_id"):
            raise HTTPException(status_code=409, detail="The item already copied its source files")
        await _check_source(request, user_id, changes["source_thread_id"])
    if "status" in changes:
        changes.update(waiting_on=None, blocked_reason=None)
    updated = await repo.update(item_id, user_id=user_id, **changes)
    if changes.get("status") in ("done", "cancelled"):
        await service.settle(request, user_id=user_id, item_id=item_id)
    return await _answer(updated, service, user_id)


@router.delete("/items/{item_id}", status_code=204, summary="Delete a work item, its subtasks and the sessions of its agents")
@require_permission("runs", "create")
@require_permission("threads", "delete")
async def delete_item(item_id: str, request: Request, config: AppConfig = Depends(get_config)) -> None:
    _enabled(config)
    _repo(request, "work_item_repo")
    try:
        await get_work_board_service(request.app).delete(request, user_id=_user_id(request), item_id=item_id)
    except BoardError as exc:
        raise _board_error(exc) from exc


def _runs(request: Request) -> Any:
    _repo(request, "work_item_repo")
    runs = request.app.state.agent_runs_host.bind(request)
    if runs is None:
        raise HTTPException(status_code=403, detail="Starting work needs a signed-in browser session")
    return runs


async def _start(request: Request, item_id: str, notes: str | None = None, acceptance: bool | None = None, after: list[str] | None = None) -> dict[str, Any]:
    runs = _runs(request)
    service = get_work_board_service(request.app)
    try:
        item = await service.start(runs, user_id=_user_id(request), item_id=item_id, notes=notes, acceptance=acceptance, after=after)
    except BoardError as exc:
        raise _board_error(exc) from exc
    return await _answer(item, service, _user_id(request))


@router.post("/items/{item_id}/start", status_code=202, summary="Run the assigned agent or team on the item, now or once the items it builds on are accepted; this also approves a proposal")
@require_permission("runs", "create")
async def start_item(item_id: str, request: Request, body: StartRequest | None = None, config: AppConfig = Depends(get_config)) -> dict[str, Any]:
    _enabled(config)
    return await _start(request, item_id, acceptance=body.acceptance if body else None, after=body.after if body else None)


@router.post("/items/{item_id}/redo", status_code=202, summary="Send a result back, or answer a stopped item, with notes for its agents")
@require_permission("runs", "create")
async def redo_item(item_id: str, body: RedoRequest, request: Request, config: AppConfig = Depends(get_config)) -> dict[str, Any]:
    _enabled(config)
    if not (notes := body.notes.strip()):
        raise HTTPException(status_code=422, detail="Say what should change")
    return await _start(request, item_id, notes)


@router.post("/items/{item_id}/take", status_code=202, summary="Take a blocked subtask as it is; the item it belongs to goes on and is returned")
@require_permission("runs", "create")
async def take_item(item_id: str, request: Request, config: AppConfig = Depends(get_config)) -> dict[str, Any]:
    _enabled(config)
    runs = _runs(request)
    service = get_work_board_service(request.app)
    try:
        return await _answer(await service.take(runs, user_id=_user_id(request), item_id=item_id), service, _user_id(request))
    except BoardError as exc:
        raise _board_error(exc) from exc


@router.post("/items/{item_id}/accept", summary="Accept the result: its files go into the conversation the item came from")
@require_permission("runs", "create")
async def accept_item(item_id: str, body: AcceptRequest, request: Request, config: AppConfig = Depends(get_config)) -> dict[str, Any]:
    _enabled(config)
    _repo(request, "work_item_repo")
    service = get_work_board_service(request.app)
    try:
        item = await service.accept(request, user_id=_user_id(request), item_id=item_id, keep_both=body.keep_both)
    except BoardError as exc:
        raise _board_error(exc) from exc
    except DeliveryConflictError as exc:
        raise HTTPException(status_code=409, detail={"code": "files_changed", "message": str(exc), "files": exc.files}) from exc
    # The form for what the result leaves opens from this answer.
    return await _answer(item, service, _user_id(request))


@router.post("/items/{item_id}/checks", summary="Run the project's tests on a result that waits for its owner")
@require_permission("runs", "create")
async def check_item(item_id: str, request: Request, config: AppConfig = Depends(get_config)) -> dict[str, Any]:
    _enabled(config)
    _repo(request, "work_item_repo")
    service = get_work_board_service(request.app)
    try:
        return await _answer(await service.check(user_id=_user_id(request), item_id=item_id), service, _user_id(request))
    except BoardError as exc:
        raise _board_error(exc) from exc


@router.post("/items/{item_id}/decline", summary="Drop a proposal or a result; nothing changes in the conversation")
@require_permission("runs", "create")
async def decline_item(item_id: str, request: Request, config: AppConfig = Depends(get_config)) -> dict[str, Any]:
    _enabled(config)
    _repo(request, "work_item_repo")
    service = get_work_board_service(request.app)
    try:
        return await _answer(await service.decline(user_id=_user_id(request), item_id=item_id), service, _user_id(request))
    except BoardError as exc:
        raise _board_error(exc) from exc


@router.post("/items/{item_id}/stop", summary="Stop the item's current run; the item returns to To do")
@require_permission("runs", "create")
async def stop_item(item_id: str, request: Request, config: AppConfig = Depends(get_config)) -> dict[str, Any]:
    _enabled(config)
    service = get_work_board_service(request.app)
    try:
        item = await service.stop(user_id=_user_id(request), item_id=item_id)
    except BoardError as exc:
        raise _board_error(exc) from exc
    return await _answer(item, service, _user_id(request))


# -- teams -------------------------------------------------------------------


async def _check_team(user_id: str, lead: str | None, reviewer: str | None, members: list[TeamMember] | None) -> None:
    names = await _agent_names(user_id) | {DEFAULT_AGENT}
    for name in [lead, reviewer, *(m.agent for m in members or [])]:
        if name and name.lower() not in names:
            raise HTTPException(status_code=422, detail=f"Agent {name} does not exist")
    if members is not None and len({m.agent.lower() for m in members}) != len(members):
        raise HTTPException(status_code=422, detail="A member appears twice")


def _members(members: list[TeamMember]) -> list[dict[str, str]]:
    return [{"agent": m.agent.lower(), "role": m.role} for m in members]


@router.get("/teams", summary="List the caller's agent teams")
@require_permission("runs", "read")
async def list_teams(request: Request, config: AppConfig = Depends(get_config)) -> dict[str, Any]:
    _enabled(config)
    return {"teams": await _repo(request, "agent_team_repo").list(user_id=_user_id(request))}


@router.post("/teams", status_code=201, summary="Create an agent team")
@require_permission("runs", "create")
async def create_team(body: TeamRequest, request: Request, config: AppConfig = Depends(get_config)) -> dict[str, Any]:
    _enabled(config)
    user_id = _user_id(request)
    await _check_team(user_id, body.lead_agent, body.reviewer_agent, body.members)
    return await _repo(request, "agent_team_repo").create(
        user_id=user_id,
        name=body.name,
        description=body.description,
        lead_agent=body.lead_agent.lower(),
        reviewer_agent=body.reviewer_agent.lower() if body.reviewer_agent else None,
        members=_members(body.members),
    )


@router.patch("/teams/{team_id}", summary="Edit an agent team")
@require_permission("runs", "create")
async def update_team(team_id: str, body: TeamUpdateRequest, request: Request, config: AppConfig = Depends(get_config)) -> dict[str, Any]:
    _enabled(config)
    user_id = _user_id(request)
    changes = body.model_dump(exclude_unset=True)
    await _check_team(user_id, body.lead_agent, body.reviewer_agent, body.members)
    if "members" in changes:
        changes["members"] = _members(body.members or [])
    for key in ("lead_agent", "reviewer_agent"):
        if changes.get(key):
            changes[key] = changes[key].lower()
    team = await _repo(request, "agent_team_repo").update(team_id, user_id=user_id, **changes)
    if team is None:
        raise HTTPException(status_code=404, detail="Team not found")
    return team


@router.delete("/teams/{team_id}", status_code=204, summary="Delete an agent team")
@require_permission("runs", "create")
async def delete_team(team_id: str, request: Request, config: AppConfig = Depends(get_config)) -> None:
    _enabled(config)
    user_id = _user_id(request)
    items = await _repo(request, "work_item_repo").list(user_id=user_id, statuses=("todo", "in_progress", "in_review", "blocked"))
    if any(item.get("assignee_kind") == "team" and item.get("assignee") == team_id for item in items):
        raise HTTPException(status_code=409, detail="Open work items are assigned to this team")
    if not await _repo(request, "agent_team_repo").delete(team_id, user_id=user_id):
        raise HTTPException(status_code=404, detail="Team not found")


# -- roster and inbox ----------------------------------------------------------


@router.get("/agents", summary="The caller's agents with their run activity and current work")
@require_permission("runs", "read")
async def agent_roster(request: Request, config: AppConfig = Depends(get_config)) -> dict[str, Any]:
    _enabled(config)
    from vassilflow.persistence.agents import get_agent_store

    user_id = _user_id(request)
    agents = await asyncio.to_thread(get_agent_store().list, user_id=user_id)
    run_store = getattr(request.app.state, "run_store", None)
    activity: dict[str, dict[str, Any]] = await run_store.agent_activity(user_id=user_id) if hasattr(run_store, "agent_activity") else {}
    items = await _repo(request, "work_item_repo").list(user_id=user_id, statuses=("in_progress", "in_review", "blocked"))
    teams = await _repo(request, "agent_team_repo").list(user_id=user_id)
    rows = []
    for agent in agents:
        current = [{"id": i["id"], "key": item_key(i), "title": i["title"], "status": i["status"], "phase": i.get("phase")} for i in items if i.get("assignee_kind") == "agent" and i.get("assignee") == agent.name]
        memberships = [
            {
                "team_id": t["id"],
                "team": t["name"],
                "role": "lead" if t["lead_agent"] == agent.name else "reviewer" if t.get("reviewer_agent") == agent.name else next((m.get("role") or "member" for m in t["members"] if m["agent"] == agent.name), None),
            }
            for t in teams
        ]
        stats = activity.get(agent.name) or {"runs": 0, "active": 0, "failed": 0, "failing": False, "last_run_at": None, "total_tokens": 0}
        rows.append(
            {
                "name": agent.name,
                "display_name": agent.display_name or agent.name,
                "description": agent.description,
                "model": agent.model,
                "state": "working" if stats["active"] or any(c["phase"] in _ACTIVE_PHASES for c in current) else "idle",
                "current_items": current,
                "teams": [m for m in memberships if m["role"]],
                **stats,
            }
        )
    rows.sort(key=lambda row: row["last_run_at"] or "", reverse=True)
    return {"agents": rows, "default_agent": activity.get("lead_agent")}


async def _waiting_threads(request: Request, user_id: str) -> list[tuple[dict[str, Any], str, str | None]]:
    """The caller's recent chats whose last run ended on a question or a tool approval, the reason and that run.

    The thread status cannot tell: a run that asked a question leaves the thread
    idle, and one that the user stopped leaves it interrupted.
    """
    from app.gateway.harness_search import THREAD_ROLE_KEY as HARNESS_ROLE_KEY

    recent = await request.app.state.thread_store.search(user_id=user_id, archived=False, exclude_managed_workers=True, limit=_INBOX_THREADS)
    # Nobody reads an answer that is given to an experiment's own thread, and an
    # agent's session on the board waits through its item.
    threads = [t for t in recent if not {HARNESS_ROLE_KEY, THREAD_ROLE_KEY} & set(t.get("metadata") or {})]
    store = getattr(request.app.state, "run_store", None)
    latest = await store.latest_statuses([t["thread_id"] for t in threads], user_id=user_id) if store is not None else {}
    waiting = [(t, latest[t["thread_id"]]) for t in threads if t["thread_id"] in latest]
    return [
        (t, "approval" if run.status == "waiting_for_input" else "waiting_for_input", run.run_id)
        for t, run in waiting
        if run.execution_status() == "waiting" and (run.run_id is None or (t.get("metadata") or {}).get(INBOX_HIDDEN_RUN_KEY) != run.run_id)
    ]


@router.get("/inbox", summary="What waits on the caller: proposals, results, blocked items, paused threads, harness results to review")
@require_permission("runs", "read")
async def inbox(request: Request, config: AppConfig = Depends(get_config)) -> dict[str, Any]:
    _enabled(config)
    user_id = _user_id(request)
    service = get_work_board_service(request.app)
    await service.sweep()
    entries: list[dict[str, Any]] = []
    blocked = await _repo(request, "work_item_repo").list(user_id=user_id, statuses=("blocked",))
    linked = {i["id"]: next((h.get("thread_id") for h in reversed(i.get("history") or []) if h.get("thread_id")), i.get("home_thread_id")) for i in blocked}
    # A part that stopped goes on with its item, so it needs nobody either while that waits for other work.
    held = {item["id"] for item in blocked if await service.waits(user_id, item)}
    for item in blocked:
        if held & {item["id"], item["parent_id"]}:
            continue
        # What a parent waits for happens in the thread of its blocked subtask, and one alone says why.
        parts = [i for i in blocked if i["parent_id"] == item["id"]] if item.get("waiting_on") == "subtask" else []
        why = parts[0] if len(parts) == 1 else item
        entries.append(
            {
                "kind": "work_item",
                "id": item["id"],
                "key": item_key(item),
                "title": item["title"],
                "reason": item.get("blocked_reason"),
                "stop": next((h.get("stop") for h in reversed(why.get("history") or []) if h.get("kind") in ("blocked", "ready", "interrupted")), None),
                "waiting_on": item.get("waiting_on"),
                "thread_id": linked[(parts or [item])[0]["id"]],
                "source_thread_id": item.get("source_thread_id"),
                "updated_at": item["updated_at"],
            }
        )
    for thread, reason, run_id in await _waiting_threads(request, user_id):
        entries.append(
            {
                "kind": "thread",
                "id": thread["thread_id"],
                "title": thread.get("display_name") or (thread.get("metadata") or {}).get("title") or thread["thread_id"],
                "reason": reason,
                "thread_id": thread["thread_id"],
                "run_id": run_id,
                "updated_at": thread.get("updated_at"),
            }
        )
    if config.harness_search.enabled:
        from app.gateway.harness_search import get_harness_search_service

        for record in await asyncio.to_thread(get_harness_search_service(request.app).awaiting_decision, user_id):
            if not await request.app.state.thread_store.check_access(record["source_thread_id"], user_id, require_existing=True):
                continue
            entries.append(
                {
                    "kind": "harness_result",
                    "id": record["experiment_id"],
                    "title": record["task"],
                    "reason": "review_result",
                    "thread_id": record["source_thread_id"],
                    "project_id": record.get("project_id"),
                    "updated_at": record.get("updated_at"),
                }
            )
    entries.sort(key=lambda entry: str(entry.get("updated_at") or ""), reverse=True)
    return {"entries": entries}


@router.put("/inbox/chats/{thread_id}/hidden", status_code=204, summary="Leave a chat's open question out of the inbox, or show it again")
@require_permission("threads", "write", owner_check=True, require_existing=True)
async def hide_chat(thread_id: ThreadId, body: HideChatRequest, request: Request, config: AppConfig = Depends(get_config)) -> None:
    """The chat itself stays as it is and can still be answered."""
    _enabled(config)
    await request.app.state.thread_store.update_metadata(thread_id, {INBOX_HIDDEN_RUN_KEY: body.run_id}, touch=False, user_id=_user_id(request))
