"""Harness search experiments, the delivery of their results, and the harness library.

Every route needs ``harness_search.enabled``. Experiments run as the caller's
own runs on copies of a thread the caller owns. The thread itself changes only
when the caller accepts a result.
"""

from __future__ import annotations

import asyncio
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from app.gateway.authz import require_permission
from app.gateway.conversation_delivery import DeliveryConflictError, ResultUnavailableError
from app.gateway.deps import get_config
from app.gateway.harness_search import DiskSpaceError, ExperimentBusyError, IncompleteResultError, get_harness_search_service
from app.gateway.project_model_policy import refuse_forbidden_models, thread_model_policy, thread_policy_projects
from vassilflow.config.app_config import AppConfig
from vassilflow.config.harness_search_config import Role, RoleModel
from vassilflow.harness_search import costs, evidence
from vassilflow.harness_search.evidence import SeedTooLargeError
from vassilflow.harness_search.product import MAX_REQUIRED, RequiredFileError
from vassilflow.persistence.thread_meta.base import THREAD_PROJECT_METADATA_KEY
from vassilflow.runtime import ConflictError

router = APIRouter(prefix="/api/harness-search", tags=["harness-search"])


class ExperimentLimits(BaseModel):
    """Caps of one experiment. An absent one is no cap; the operator's own caps still hold."""

    model_config = ConfigDict(extra="forbid")

    run_tokens: int | None = Field(default=None, ge=1000)
    run_calls: int | None = Field(default=None, ge=1)
    experiment_tokens: int | None = Field(default=None, ge=1000)
    experiment_calls: int | None = Field(default=None, ge=1)


class ExperimentCreateRequest(BaseModel):
    source_thread_id: str = Field(..., min_length=1, max_length=128, description="Thread whose files every rollout starts from; it is never written")
    task: str = Field(..., min_length=1, max_length=20000, description="The request each rollout receives, verbatim")
    k: int = Field(default=1, ge=1, le=5, description="Experiment size: 4k rollouts and 3k editing sessions; focused: 2k + 1 rollouts and k sessions")
    mode: Literal["parallel", "sequential", "focused"] = Field(
        default="parallel",
        description="parallel: k independent candidates and finals; sequential: k rounds, each editing the harness of the round before; focused: only in the optimized profile, k + 1 base runs and k rounds of one editing session",
    )
    profile: Literal["reference", "optimized"] | None = Field(default=None, description="reference: the published method; optimized: every valid result takes part in the choice; harness_search.profile when absent")
    editor_model: str | None = Field(default=None, max_length=200, description="Model for the sessions that edit, choose and reflect; harness_search.editor_model when absent, else the model of the request")
    roles: dict[Role, RoleModel] = Field(default_factory=dict, description="Model and reasoning effort per role, on top of harness_search.roles")
    required_files: list[Annotated[str, Field(max_length=500)]] = Field(default_factory=list, max_length=MAX_REQUIRED, description="Files below workspace/ or outputs/ that a result must hold; read from the request when absent")
    prompt_wording: Literal["evidence", "google"] = Field(default="evidence", description="google keeps the published sentences where VassilFlow words them otherwise")
    reflect: bool = Field(default=True, description="Write a lesson for later requests at the end")
    library: Literal["read_write", "read", "off"] = Field(default="read_write", description="Whether the experiment reads the project's lessons and adds one")
    library_tag: str | None = Field(default=None, pattern=r"^[A-Za-z0-9._-]{1,64}$", description="Keeps the lessons of one benchmark arm or repeat apart from all others")
    limits: ExperimentLimits | None = Field(default=None, description="Caps on tokens and model calls; those of harness_search when absent")
    context: dict[str, Any] | None = Field(default=None, description="Run settings for every rollout and session, as the chat sends them; only the keys in RUN_CONTEXT_KEYS")


# The chat's run settings an experiment may reuse; run admission still checks each one.
RUN_CONTEXT_KEYS = frozenset({"model_name", "thinking_enabled", "reasoning_effort", "is_plan_mode", "subagent_enabled", "mode_default_fields"})


class AcceptRequest(BaseModel):
    label: str | None = Field(default=None, max_length=32, description="Rollout to deliver, for example base1; the chosen result when absent")
    allow_incomplete: bool = Field(default=False, description="Take a result that the host's checks found unfinished or broken")


def _enabled(config: AppConfig) -> None:
    if not config.harness_search.enabled:
        raise HTTPException(status_code=404, detail="Harness search is disabled; set harness_search.enabled in config.yaml")


def _limits(config: AppConfig, wanted: ExperimentLimits | None) -> costs.Limits:
    """The caps of the request, never above the operator's."""
    settings = config.harness_search
    asked = wanted or ExperimentLimits()

    def lower(own: int | None, limit: int | None) -> int | None:
        return min((value for value in (own, limit) if value is not None), default=None)

    return costs.Limits(
        lower(asked.run_tokens, settings.max_run_tokens),
        lower(asked.run_calls, settings.max_run_calls),
        lower(asked.experiment_tokens, settings.max_experiment_tokens),
        lower(asked.experiment_calls, settings.max_experiment_calls),
    )


def _user_id(request: Request) -> str:
    user = getattr(request.state, "user", None)
    if user is None:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return str(user.id)


def _summary(record: dict[str, Any]) -> dict[str, Any]:
    result = record.get("result") or {}
    keys = ("experiment_id", "state", "source_thread_id", "project_id", "task", "k", "mode", "profile", "editor_model", "created_at", "started_at", "finished_at", "error", "lesson_id", "decision")
    spent = (result.get("cost") or {}).get("total") or {}
    return {key: record.get(key) for key in keys} | {
        "step": result.get("step"),
        "outcome": result.get("outcome"),
        "chosen": result.get("chosen"),
        "candidates": result.get("candidates") or [],
        "total_tokens": spent.get("total_tokens"),
        "steps_done": len(result.get("rollouts") or {}) + len(result.get("stages") or {}) + bool(result.get("selection")) + bool(result.get("reflection")),
    }


async def _source_titles(request: Request, user_id: str, thread_ids: set[str]) -> dict[str, str]:
    """Titles of the source conversations that still exist; an untitled one has an empty title."""
    store = request.app.state.thread_store
    rows = await asyncio.gather(*(store.get(thread_id, user_id=user_id) for thread_id in thread_ids))
    return {thread_id: row.get("display_name") or (row.get("metadata") or {}).get("title") or "" for thread_id, row in zip(thread_ids, rows, strict=True) if row}


@router.post("/experiments", status_code=202, summary="Start a harness search experiment")
@require_permission("runs", "create")
async def create_experiment(body: ExperimentCreateRequest, request: Request, config: AppConfig = Depends(get_config)) -> dict[str, Any]:
    _enabled(config)
    if body.context and (extra := sorted(set(body.context) - RUN_CONTEXT_KEYS)):
        raise HTTPException(status_code=422, detail=f"Unsupported run settings: {', '.join(extra)}")
    if body.k > config.harness_search.max_k:
        raise HTTPException(status_code=422, detail=f"k is limited to {config.harness_search.max_k} by harness_search.max_k")
    profile = body.profile or config.harness_search.profile
    if body.mode == "focused" and profile != "optimized":
        raise HTTPException(status_code=422, detail="The focused mode belongs to the optimized profile")
    if not config.sandbox.use.endswith("LocalSandboxProvider"):
        raise HTTPException(status_code=409, detail="Harness search copies thread files on this host and needs the local sandbox")
    user_id = _user_id(request)
    store = request.app.state.thread_store
    if not await store.check_access(body.source_thread_id, user_id, require_existing=True):
        raise HTTPException(status_code=404, detail="Thread not found")
    record = await store.get(body.source_thread_id, user_id=user_id)
    project_id = ((record or {}).get("metadata") or {}).get(THREAD_PROJECT_METADATA_KEY)
    policies = await thread_policy_projects(request.app, body.source_thread_id)
    editor_model = body.editor_model or config.harness_search.editor_model
    roles = {role: wanted.model_dump(exclude_none=True) for role, wanted in {**config.harness_search.roles, **body.roles}.items()}
    named = {"editor_model": editor_model, **{f"roles.{role}.model": wanted.get("model") for role, wanted in roles.items()}}
    # The first session comes after the base rollouts, so a model that cannot run is refused here.
    for field, name in named.items():
        if not name:
            continue
        if config.get_model_config(name) is None:
            raise HTTPException(status_code=422, detail=f"{field} {name!r} is not a configured model")
        async with thread_model_policy(request, body.source_thread_id):
            refuse_forbidden_models(config, name)
    runs = request.app.state.agent_runs_host.bind(request)
    if runs is None:
        raise HTTPException(status_code=403, detail="Harness search needs a signed-in browser session")
    service = get_harness_search_service(request.app)
    try:
        project_id = project_id if isinstance(project_id, str) else None
        started = await service.start(
            runs,
            user_id=user_id,
            source_thread_id=body.source_thread_id,
            project_id=project_id,
            task=body.task,
            k=body.k,
            mode=body.mode,
            run_context=body.context,
            editor_model=editor_model,
            profile=profile,
            roles=roles,
            required_files=body.required_files,
            prompt_wording=body.prompt_wording,
            reflect=body.reflect,
            library=body.library,
            library_tag=body.library_tag,
            limits=_limits(config, body.limits),
            policy_projects=policies,
            run_store=getattr(request.app.state, "run_store", None),
            event_store=getattr(request.app.state, "run_event_store", None),
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except SeedTooLargeError as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from exc
    except DiskSpaceError as exc:
        raise HTTPException(status_code=507, detail=str(exc)) from exc
    except RequiredFileError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return _summary(started)


@router.get("/experiments", summary="List harness search experiments")
@require_permission("runs", "read")
async def list_experiments(request: Request, config: AppConfig = Depends(get_config)) -> dict[str, Any]:
    _enabled(config)
    service, user_id = get_harness_search_service(request.app), _user_id(request)
    records = await asyncio.to_thread(service.list, user_id)
    titles = await _source_titles(request, user_id, {record["source_thread_id"] for record in records})
    # ``busy`` also counts the experiment of another user, about which nothing else is said.
    return {"experiments": [_summary(record) | {"source_title": titles.get(record["source_thread_id"])} for record in records], "busy": service.busy}


@router.get("/experiments/{experiment_id}", summary="Read one harness search experiment")
@require_permission("runs", "read")
async def get_experiment(experiment_id: str, request: Request, config: AppConfig = Depends(get_config)) -> dict[str, Any]:
    _enabled(config)
    user_id = _user_id(request)
    record = await asyncio.to_thread(get_harness_search_service(request.app).get, user_id, experiment_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Experiment not found")
    titles = await _source_titles(request, user_id, {record["source_thread_id"]})
    return record | {"source_title": titles.get(record["source_thread_id"])}


@router.delete("/experiments/{experiment_id}", status_code=204, summary="Delete an experiment with its copies, results and run threads")
@require_permission("threads", "delete")
async def delete_experiment(experiment_id: str, request: Request, config: AppConfig = Depends(get_config)) -> None:
    """The source conversation, the files accepted into it and the lesson stay."""
    _enabled(config)
    try:
        await get_harness_search_service(request.app).delete(request, _user_id(request), experiment_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Experiment not found") from exc
    except ExperimentBusyError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/experiments/{experiment_id}/cancel", summary="Cancel the running experiment")
@require_permission("runs", "create")
async def cancel_experiment(experiment_id: str, request: Request, config: AppConfig = Depends(get_config)) -> dict[str, Any]:
    _enabled(config)
    if not await get_harness_search_service(request.app).cancel(_user_id(request), experiment_id):
        raise HTTPException(status_code=409, detail="This experiment is not running")
    return {"experiment_id": experiment_id, "state": "cancelled"}


# Diff text per file in one answer; the whole file is served by the artifacts route.
_MAX_DIFF_CHARS = 200_000


@router.get("/experiments/{experiment_id}/rollouts/{label}", summary="Read what one rollout produced")
@require_permission("runs", "read")
async def get_rollout(experiment_id: str, label: str, request: Request, config: AppConfig = Depends(get_config)) -> dict[str, Any]:
    _enabled(config)
    service, user_id = get_harness_search_service(request.app), _user_id(request)

    def read() -> dict[str, Any]:
        _, view, result, seed = service.rollout(user_id, experiment_id, label)
        files = [evidence.file_change(rel, seed, result) for rel in view["changed"]]
        for change in files:
            if change["diff"] and len(change["diff"]) > _MAX_DIFF_CHARS:
                change.update(diff=change["diff"][:_MAX_DIFF_CHARS], diff_cut=True)
        return {**view, "files": files}

    try:
        return await asyncio.to_thread(read)
    except (KeyError, ResultUnavailableError) as exc:
        raise HTTPException(status_code=404, detail="Result not found") from exc


@router.post("/experiments/{experiment_id}/accept", summary="Put a result into the source conversation")
@require_permission("runs", "create")
async def accept_result(experiment_id: str, body: AcceptRequest, request: Request, config: AppConfig = Depends(get_config)) -> dict[str, Any]:
    _enabled(config)
    service, user_id = get_harness_search_service(request.app), _user_id(request)
    record = await asyncio.to_thread(service.get, user_id, experiment_id)
    if record is None or not await request.app.state.thread_store.check_access(record["source_thread_id"], user_id, require_existing=True):
        raise HTTPException(status_code=404, detail="Experiment or its conversation not found")
    label = body.label or (record.get("result") or {}).get("chosen")
    if not label:
        raise HTTPException(status_code=409, detail="This experiment has no result to accept yet")
    try:
        return _summary(await service.deliver(request, user_id, experiment_id, label, incomplete=body.allow_incomplete))
    except ResultUnavailableError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except IncompleteResultError as exc:
        raise HTTPException(status_code=409, detail={"code": "result_incomplete", "message": str(exc), "problems": exc.problems}) from exc
    except DeliveryConflictError as exc:
        raise HTTPException(status_code=409, detail={"code": "files_changed", "message": str(exc), "files": exc.files}) from exc
    except ExperimentBusyError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ConflictError as exc:
        raise HTTPException(status_code=409, detail="The conversation has a run in flight; accept the result after it finishes") from exc


@router.post("/experiments/{experiment_id}/decline", summary="Keep the source conversation as it is")
@require_permission("runs", "create")
async def decline_result(experiment_id: str, request: Request, config: AppConfig = Depends(get_config)) -> dict[str, Any]:
    _enabled(config)
    try:
        return _summary(await get_harness_search_service(request.app).decline(_user_id(request), experiment_id))
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Experiment not found") from exc
    except ResultUnavailableError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/lessons", summary="List harness library entries")
@require_permission("runs", "read")
async def list_lessons(request: Request, project_id: str | None = None, config: AppConfig = Depends(get_config)) -> dict[str, Any]:
    _enabled(config)
    service = get_harness_search_service(request.app)
    return {"lessons": await asyncio.to_thread(service.store.lessons, _user_id(request), project_id=project_id)}


@router.delete("/lessons/{lesson_id}", status_code=204, summary="Remove a harness library entry")
@require_permission("runs", "create")
async def forget_lesson(lesson_id: str, request: Request, config: AppConfig = Depends(get_config)) -> None:
    _enabled(config)
    if not await asyncio.to_thread(get_harness_search_service(request.app).store.forget_lesson, _user_id(request), lesson_id):
        raise HTTPException(status_code=404, detail="Lesson not found")
