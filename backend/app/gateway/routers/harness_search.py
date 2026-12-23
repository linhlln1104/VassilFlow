"""Harness search experiments, the delivery of their results, and the harness library.

Every route needs ``harness_search.enabled``. Experiments run as the caller's
own runs on copies of a thread the caller owns. The thread itself changes only
when the caller accepts a result.
"""

from __future__ import annotations

import asyncio
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from app.gateway.authz import require_permission
from app.gateway.conversation_delivery import DeliveryConflictError, ResultUnavailableError
from app.gateway.deps import get_config
from app.gateway.harness_search import get_harness_search_service
from app.gateway.project_model_policy import refuse_forbidden_models, thread_model_policy, thread_policy_projects
from vassilflow.config.app_config import AppConfig
from vassilflow.harness_search import evidence
from vassilflow.harness_search.evidence import SeedTooLargeError
from vassilflow.persistence.thread_meta.base import THREAD_PROJECT_METADATA_KEY
from vassilflow.runtime import ConflictError

router = APIRouter(prefix="/api/harness-search", tags=["harness-search"])


class ExperimentCreateRequest(BaseModel):
    source_thread_id: str = Field(..., min_length=1, max_length=128, description="Thread whose files every rollout starts from; it is never written")
    task: str = Field(..., min_length=1, max_length=20000, description="The request each rollout receives, verbatim")
    k: int = Field(default=1, ge=1, le=4, description="Experiment size: 4k rollouts and 3k editing sessions")
    mode: Literal["parallel", "sequential"] = Field(default="parallel", description="parallel: k independent candidates and finals; sequential: k rounds, each editing the harness of the round before")
    editor_model: str | None = Field(default=None, max_length=200, description="Model for the sessions that edit, choose and reflect; harness_search.editor_model when absent, else the model of the request")
    context: dict[str, Any] | None = Field(default=None, description="Run settings for every rollout and session, as the chat sends them; only the keys in RUN_CONTEXT_KEYS")


# The chat's run settings an experiment may reuse; run admission still checks each one.
RUN_CONTEXT_KEYS = frozenset({"model_name", "thinking_enabled", "reasoning_effort", "is_plan_mode", "subagent_enabled", "mode_default_fields"})


class AcceptRequest(BaseModel):
    label: str | None = Field(default=None, max_length=32, description="Rollout to deliver, for example base1; the chosen final when absent")


def _enabled(config: AppConfig) -> None:
    if not config.harness_search.enabled:
        raise HTTPException(status_code=404, detail="Harness search is disabled; set harness_search.enabled in config.yaml")


def _user_id(request: Request) -> str:
    user = getattr(request.state, "user", None)
    if user is None:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return str(user.id)


def _summary(record: dict[str, Any]) -> dict[str, Any]:
    result = record.get("result") or {}
    keys = ("experiment_id", "state", "source_thread_id", "project_id", "task", "k", "mode", "created_at", "started_at", "finished_at", "error", "lesson_id", "decision")
    return {key: record.get(key) for key in keys} | {"step": result.get("step"), "outcome": result.get("outcome"), "chosen": result.get("chosen")}


@router.post("/experiments", status_code=202, summary="Start a harness search experiment")
@require_permission("runs", "create")
async def create_experiment(body: ExperimentCreateRequest, request: Request, config: AppConfig = Depends(get_config)) -> dict[str, Any]:
    _enabled(config)
    if body.context and (extra := sorted(set(body.context) - RUN_CONTEXT_KEYS)):
        raise HTTPException(status_code=422, detail=f"Unsupported run settings: {', '.join(extra)}")
    if body.k > config.harness_search.max_k:
        raise HTTPException(status_code=422, detail=f"k is limited to {config.harness_search.max_k} by harness_search.max_k")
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
    if editor_model:
        # The first session comes after the base rollouts, so a model that cannot run is refused here.
        if config.get_model_config(editor_model) is None:
            raise HTTPException(status_code=422, detail=f"editor_model {editor_model!r} is not a configured model")
        async with thread_model_policy(request, body.source_thread_id):
            refuse_forbidden_models(config, editor_model)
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
            policy_projects=policies,
            run_store=getattr(request.app.state, "run_store", None),
            event_store=getattr(request.app.state, "run_event_store", None),
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except SeedTooLargeError as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from exc
    return _summary(started)


@router.get("/experiments", summary="List harness search experiments")
@require_permission("runs", "read")
async def list_experiments(request: Request, config: AppConfig = Depends(get_config)) -> dict[str, Any]:
    _enabled(config)
    records = await asyncio.to_thread(get_harness_search_service(request.app).list, _user_id(request))
    return {"experiments": [_summary(record) for record in records]}


@router.get("/experiments/{experiment_id}", summary="Read one harness search experiment")
@require_permission("runs", "read")
async def get_experiment(experiment_id: str, request: Request, config: AppConfig = Depends(get_config)) -> dict[str, Any]:
    _enabled(config)
    record = await asyncio.to_thread(get_harness_search_service(request.app).get, _user_id(request), experiment_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Experiment not found")
    return record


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
        return _summary(await service.deliver(request, user_id, experiment_id, label))
    except ResultUnavailableError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except DeliveryConflictError as exc:
        raise HTTPException(status_code=409, detail={"code": "files_changed", "message": str(exc), "files": exc.files}) from exc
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
