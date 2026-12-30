"""Read-only feature-flag endpoint for the frontend bootstrap.

Reports which optional features are exposed over HTTP so the frontend can gate
UI and avoid firing requests that the backend would reject. Config-only flags
read through ``get_config`` so edits to ``config.yaml`` take effect on the next
request, while startup-scoped capabilities report the runtime that actually
started.
"""

from typing import Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from app.gateway.browser_capability import browser_capability
from app.gateway.conversation_access import conversation_references_enabled
from app.gateway.deps import get_config
from app.gateway.routers.thread_activity import thread_activity_available
from app.gateway.run_models import MAX_CONVERSATION_REFERENCES
from vassilflow.config.app_config import AppConfig
from vassilflow.config.hitl_approval_config import windows_project_owner
from vassilflow.knowledge.providers import get_knowledge_capabilities
from vassilflow.runtime.user_context import get_effective_user_id
from vassilflow.scheduler.runtime import scheduler_tools_enabled
from vassilflow.subagents.capacity import configured_subagent_max_running

router = APIRouter(prefix="/api", tags=["features"])


class AgentsApiFeature(BaseModel):
    """Availability of the custom-agent management API."""

    enabled: bool = Field(..., description="Whether the agents_api routes are exposed over HTTP")


class BrowserControlFeature(BaseModel):
    """Availability of live agentic browser control."""

    enabled: bool = Field(..., description="Whether the live browser routes and UI are available")


class McpTasksFeature(BaseModel):
    """Availability of the durable MCP task runtime."""

    enabled: bool = Field(..., description="Whether durable MCP task APIs and UI are available")


class SubagentBatchesFeature(BaseModel):
    """Persistence, worker, and process capacity for native-subagent batches."""

    enabled: bool = Field(..., description="Compatibility alias for worker_running")
    repository_available: bool = Field(..., description="Whether durable batch history APIs are available")
    worker_running: bool = Field(..., description="Whether this Gateway process is executing durable batch work")
    max_running: int = Field(..., description="Native subagent execution slots in this Gateway process")


class ConversationReferencesFeature(BaseModel):
    """Availability of explicit conversation references on run requests."""

    enabled: bool = Field(..., description="Whether the opt-in read_conversation tool is configured, so run requests may carry conversation_references")
    max_references: int = Field(..., description="Maximum conversation references accepted on one run request")


class KnowledgeBaseFeature(BaseModel):
    """Availability of capability-driven retrieval scope selection in chat."""

    scope_selection_enabled: bool = Field(
        ...,
        description="Whether chat may select a per-message knowledge retrieval scope",
    )


class ScheduledTasksFeature(BaseModel):
    """Availability of scheduled tasks in this Gateway process."""

    available: bool = Field(..., description="Whether the scheduled-task APIs have persistence (tasks can be listed and managed)")
    running: bool = Field(..., description="Whether this process's scheduler poller is running, so tasks run on schedule and new tasks can be created")
    tool_enabled: bool = Field(..., description="Whether chats can create and manage tasks and scheduled runs can stop their own schedule")
    min_interval_seconds: int = Field(..., description="Shortest interval and earliest one-time delay, in seconds")
    group_notifications: bool = Field(..., description="Whether scheduled tasks support explicitly selected group notifications")


class ThreadActivityFeature(BaseModel):
    """Availability of the activity feed and per-user read markers."""

    available: bool = Field(..., description="Whether GET /api/thread-activity, POST /api/threads/{thread_id}/read and the thread search `unread` field work (SQL persistence)")


class ToolApprovalFeature(BaseModel):
    enabled: bool = False
    default_mode: Literal["ask", "auto", "full"] = "ask"
    allowed_modes: list[Literal["ask", "auto", "full"]] = Field(default_factory=list)


class HarnessFeature(BaseModel):
    """Read-only view of the harness mechanisms the operator set in config.yaml."""

    progress_guard: bool = False
    step_budget: bool = False
    compaction_rearm_fraction: float | None = None
    handoff_sections: bool = False
    write_check: bool = False
    run_verdict: bool = False
    judge: bool = False
    data_policy: str = "any"
    harness_search: bool = False
    harness_search_max_k: int = 1
    harness_search_profile: str = "reference"
    model_routing: bool = False
    auto_delegate: bool = False
    parallel_subtasks: int = 1


def _harness_feature(config: object) -> HarnessFeature:
    # Test doubles and older configs may lack a section; a missing one reads as off.
    def section(name: str) -> object:
        return getattr(config, name, None)

    def flag(name: str, field: str) -> bool:
        return getattr(section(name), field, False) is True

    progress_guard = section("progress_guard")
    parallel = getattr(section("work_board"), "max_parallel_subtasks", 1) if flag("work_board", "enabled") else 1
    rearm = getattr(section("summarization"), "rearm_growth_fraction", None)
    max_k = getattr(section("harness_search"), "max_k", 1)
    return HarnessFeature(
        progress_guard=flag("progress_guard", "enabled"),
        step_budget=flag("progress_guard", "enabled") and getattr(getattr(progress_guard, "step_budget", None), "enabled", False) is True,
        compaction_rearm_fraction=rearm if isinstance(rearm, float) else None,
        handoff_sections=flag("summarization", "handoff_sections"),
        write_check=flag("write_check", "enabled"),
        run_verdict=flag("write_check", "verdict_enabled"),
        judge=flag("verification", "judge_enabled"),
        data_policy=str(getattr(section("model_policy"), "data_policy", "any") or "any"),
        harness_search=flag("harness_search", "enabled"),
        harness_search_max_k=max_k if type(max_k) is int else 1,
        harness_search_profile="optimized" if getattr(section("harness_search"), "profile", None) == "optimized" else "reference",
        model_routing=getattr(getattr(section("model_policy"), "routing", None), "enabled", False) is True,
        auto_delegate=flag("subagents", "auto_delegate"),
        parallel_subtasks=parallel if type(parallel) is int else 1,
    )


class VoiceInputFeature(BaseModel):
    enabled: bool = False
    max_audio_bytes: int = 0
    max_duration_seconds: int = 0


class FeaturesResponse(BaseModel):
    """Frontend-facing feature availability flags."""

    agents_api: AgentsApiFeature
    browser_control: BrowserControlFeature
    mcp_tasks: McpTasksFeature
    subagent_batches: SubagentBatchesFeature
    conversation_references: ConversationReferencesFeature
    knowledge_base: KnowledgeBaseFeature
    scheduled_tasks: ScheduledTasksFeature
    thread_activity: ThreadActivityFeature
    run_inputs: bool = False
    sidebar_run_status: bool = False
    work_board: bool = False
    harness: HarnessFeature = Field(default_factory=HarnessFeature)
    voice_input: VoiceInputFeature = Field(default_factory=VoiceInputFeature)
    tool_approval: ToolApprovalFeature = Field(default_factory=ToolApprovalFeature)


@router.get(
    "/features",
    response_model=FeaturesResponse,
    summary="List Feature Flags",
    description="Report which optional features are available, so the frontend can gate UI before issuing requests.",
)
async def list_features(request: Request, config: AppConfig = Depends(get_config)) -> FeaturesResponse:
    """Return availability of optional frontend features."""
    browser = browser_capability(config)
    approval = getattr(config, "hitl_approval", None)
    tool_approval = ToolApprovalFeature(enabled=approval.enabled, default_mode=approval.default_mode, allowed_modes=approval.allowed_modes) if approval is not None else ToolApprovalFeature()
    if not tool_approval.enabled and windows_project_owner(get_effective_user_id()):
        tool_approval = ToolApprovalFeature(enabled=True, allowed_modes=["ask"])
    voice = getattr(config, "voice_input", None)
    subagent_batch_worker_running = bool(getattr(request.app.state, "subagent_batches_available", False))
    return FeaturesResponse(
        voice_input=VoiceInputFeature(enabled=True, max_audio_bytes=voice.max_audio_bytes, max_duration_seconds=voice.max_duration_seconds) if voice is not None else VoiceInputFeature(),
        tool_approval=tool_approval,
        run_inputs=getattr(getattr(request.app.state, "run_manager", None), "input_store", None) is not None,
        sidebar_run_status=getattr(config, "sidebar_run_status", False),
        harness=_harness_feature(config),
        work_board=bool(getattr(getattr(config, "work_board", None), "enabled", False)) and getattr(request.app.state, "work_item_repo", None) is not None,
        agents_api=AgentsApiFeature(enabled=config.agents_api.enabled),
        browser_control=BrowserControlFeature(enabled=browser.available),
        # MCP task bindings and the submitter are startup-scoped. Report the
        # capability that actually started rather than a hot-reloaded config
        # value that would require a Gateway restart to take effect.
        mcp_tasks=McpTasksFeature(enabled=bool(getattr(request.app.state, "mcp_tasks_available", False))),
        subagent_batches=SubagentBatchesFeature(
            # Keep the historical `enabled` field as a compatibility alias
            # while exposing read persistence independently from execution.
            # A stopped/disabled worker must not hide durable history/export.
            enabled=subagent_batch_worker_running,
            repository_available=getattr(request.app.state, "subagent_batch_repo", None) is not None,
            worker_running=subagent_batch_worker_running,
            max_running=configured_subagent_max_running(),
        ),
        # Same predicate as run admission (``prepare_conversation_reader``), read
        # through ``get_config`` so enabling the tool in config.yaml shows up
        # without a restart. A UI with no entry point still needs no change here.
        conversation_references=ConversationReferencesFeature(
            enabled=conversation_references_enabled(config),
            max_references=MAX_CONVERSATION_REFERENCES,
        ),
        knowledge_base=KnowledgeBaseFeature(
            scope_selection_enabled=_knowledge_scope_selection_enabled(config, getattr(request.app.state, "extensions", None)),
        ),
        scheduled_tasks=_scheduled_tasks_feature(request, config),
        # Startup-scoped: the read repository exists only with SQL persistence.
        thread_activity=ThreadActivityFeature(available=thread_activity_available(request.app.state)),
    )


def _scheduled_tasks_feature(request: Request, config: AppConfig) -> ScheduledTasksFeature:
    # Repository and service are startup-scoped (same rationale as mcp_tasks):
    # report what this process actually started.
    state = request.app.state
    service = getattr(state, "scheduled_task_service", None)
    running = bool(getattr(service, "is_running", False))
    scheduler = getattr(config, "scheduler", None)
    repository_available = getattr(state, "scheduled_task_repo", None) is not None
    return ScheduledTasksFeature(
        available=repository_available,
        running=running,
        tool_enabled=running and scheduler_tools_enabled(config),
        min_interval_seconds=int(getattr(scheduler, "min_once_delay_seconds", 60)),
        group_notifications=repository_available and bool(getattr(getattr(config, "channel_connections", None), "enabled", False)),
    )


def _knowledge_scope_selection_enabled(config: AppConfig, extensions=None) -> bool:
    """Selection UI requires both a catalog and dataset filtering."""
    settings = config.knowledge_base
    if not settings.enabled or not settings.scope_selection_enabled:
        return False
    capabilities = get_knowledge_capabilities(config, extensions=extensions)
    return capabilities.supports("catalog") and capabilities.supports("dataset_filter")
