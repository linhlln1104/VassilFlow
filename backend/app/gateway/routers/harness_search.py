"""Harness search experiments and the per-project harness library.

Every route needs ``harness_search.enabled``. Experiments run as the caller's
own runs on copies of a thread the caller owns; lessons are scoped to the
caller and the project, and an approval binds the exact harness the reviewer
read.
"""

from __future__ import annotations

import asyncio
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from app.gateway.authz import require_permission
from app.gateway.deps import get_config
from app.gateway.harness_search import get_harness_search_service
from app.gateway.project_model_policy import policy_projects
from vassilflow.config.app_config import AppConfig
from vassilflow.harness_search.evidence import SeedTooLargeError
from vassilflow.persistence.thread_meta.base import THREAD_PROJECT_METADATA_KEY

router = APIRouter(prefix="/api/harness-search", tags=["harness-search"])


class ExperimentCreateRequest(BaseModel):
    source_thread_id: str = Field(..., min_length=1, max_length=128, description="Thread whose files every rollout starts from; it is never written")
    task: str = Field(..., min_length=1, max_length=20000, description="The request each rollout receives, verbatim")
    k: int = Field(default=1, ge=1, le=4, description="Experiment width: 4k rollouts and 3k proposer sessions")
    confirm_tasks: list[Annotated[str, Field(min_length=1, max_length=20000)]] = Field(
        default_factory=list, max_length=6, description="Other requests of the same kind for the confirmation rollouts; without them the task itself is repeated, which says nothing about reuse"
    )
    context: dict[str, Any] | None = Field(default=None, description="Run settings for every rollout and session, as the chat sends them; only the keys in RUN_CONTEXT_KEYS")


# The chat's run settings an experiment may reuse; run admission still checks each one.
RUN_CONTEXT_KEYS = frozenset({"model_name", "thinking_enabled", "reasoning_effort", "is_plan_mode", "subagent_enabled", "mode_default_fields"})


class LessonDecisionRequest(BaseModel):
    action: str = Field(..., pattern="^(approve|revoke)$")
    content_hash: str | None = Field(default=None, max_length=64, description="Required to approve: the content_hash of the harness you reviewed")
    reason: str | None = Field(default=None, max_length=500)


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
    return {key: record.get(key) for key in ("experiment_id", "state", "source_thread_id", "project_id", "k", "created_at", "started_at", "finished_at", "error", "lesson_id")} | {
        "step": result.get("step"),
        "chosen": result.get("chosen"),
        "chosen_is_base": result.get("chosen_is_base"),
    }


@router.post("/experiments", status_code=202, summary="Start a harness search experiment")
@require_permission("runs", "create")
async def create_experiment(body: ExperimentCreateRequest, request: Request, config: AppConfig = Depends(get_config)) -> dict[str, Any]:
    _enabled(config)
    if body.context and (extra := sorted(set(body.context) - RUN_CONTEXT_KEYS)):
        raise HTTPException(status_code=422, detail=f"Unsupported run settings: {', '.join(extra)}")
    if body.k > config.harness_search.max_k:
        raise HTTPException(status_code=422, detail=f"k is limited to {config.harness_search.max_k} by harness_search.max_k")
    if len(body.confirm_tasks) > config.harness_search.confirm_rollouts:
        raise HTTPException(status_code=422, detail=f"At most {config.harness_search.confirm_rollouts} confirm_tasks fit; harness_search.confirm_rollouts sets the number of confirmation pairs")
    if not config.sandbox.use.endswith("LocalSandboxProvider"):
        raise HTTPException(status_code=409, detail="Harness search copies thread files on this host and needs the local sandbox")
    user_id = _user_id(request)
    store = request.app.state.thread_store
    if not await store.check_access(body.source_thread_id, user_id, require_existing=True):
        raise HTTPException(status_code=404, detail="Thread not found")
    record = await store.get(body.source_thread_id, user_id=user_id)
    project_id = ((record or {}).get("metadata") or {}).get(THREAD_PROJECT_METADATA_KEY)
    policies = policy_projects(record)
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
            run_context=body.context,
            policy_projects=policies,
            confirm_tasks=body.confirm_tasks,
            run_store=getattr(request.app.state, "run_store", None),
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


@router.get("/lessons", summary="List harness library entries")
@require_permission("runs", "read")
async def list_lessons(request: Request, project_id: str | None = None, config: AppConfig = Depends(get_config)) -> dict[str, Any]:
    _enabled(config)
    service = get_harness_search_service(request.app)
    return {"lessons": await asyncio.to_thread(service.store.lessons, _user_id(request), project_id=project_id)}


@router.post("/lessons/{lesson_id}/decision", summary="Approve or revoke a harness library entry")
@require_permission("runs", "create")
async def decide_lesson(lesson_id: str, body: LessonDecisionRequest, request: Request, config: AppConfig = Depends(get_config)) -> dict[str, Any]:
    _enabled(config)
    service = get_harness_search_service(request.app)
    try:
        return await asyncio.to_thread(service.store.decide, _user_id(request), lesson_id, action=body.action, content_hash=body.content_hash, reason=body.reason)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Lesson not found") from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
