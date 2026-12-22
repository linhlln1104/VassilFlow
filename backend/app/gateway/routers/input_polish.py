import asyncio
import logging
import re
from collections import Counter
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

import vassilflow.utils.llm_text as llm_text
from app.gateway.authz import _is_internal_caller, authorize_model_use, require_permission
from app.gateway.deps import get_config, get_current_user_from_request
from app.gateway.project_model_policy import thread_model_policy
from vassilflow.agents.middlewares.model_length_termination_detectors import (
    OllamaLengthDetector,
    default_detectors,
)
from vassilflow.config.app_config import AppConfig
from vassilflow.models.data_policy import ModelDataPolicyError
from vassilflow.utils.oneshot_llm import run_oneshot_llm_detailed

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["input-polish"])

# The composer protects ambiguous mentions with numbered placeholders. Also
# match invented names so model-generated references never enter the draft.
_REFERENCE = re.compile(r"\[\[VASSILFLOW_REF_[^\[\]\r\n]*\]\]")


class InputPolishRequest(BaseModel):
    text: str = Field(..., description="Draft text currently shown in the composer")
    locale: str | None = Field(default=None, description="Legacy UI locale, ignored when rewriting the draft")
    thread_id: str | None = Field(default=None, description="Thread the draft is for; its project's data policy applies")
    project_id: str | None = Field(default=None, max_length=64, description="Project of a chat that has no thread yet; its data policy applies")


class InputPolishResponse(BaseModel):
    rewritten_text: str = Field(..., description="Polished draft text")
    changed: bool = Field(..., description="Whether the model changed the original draft")


def _is_length_capped(message: Any) -> bool:
    """Provider-normalized length-cap detection."""
    detectors = (*default_detectors(), OllamaLengthDetector())
    return any(detector.detect(message) is not None for detector in detectors)


def _clean_rewritten_text(text: str) -> str:
    # The polished draft may legitimately contain a literal "<think>" substring
    # (e.g. a draft that asks about the tag), so do NOT truncate at a dangling
    # open tag here — that would silently drop the rest of a valid rewrite and
    # can produce a spurious 503. Complete <think>...</think> blocks are still
    # removed.
    candidate = llm_text.strip_think_blocks(text, truncate_unclosed=False)
    candidate = llm_text.strip_markdown_code_fence(candidate)
    return candidate.strip()


def _build_system_instruction(*, has_references: bool) -> str:
    reference_rule = "Copy each [[VASSILFLOW_REF_...]] placeholder exactly once and keep it attached to the same clause if you reorder the draft.\n" if has_references else ""
    return (
        "You are VassilFlow's pre-send prompt optimizer.\n"
        "Rewrite the user's rough draft into a clearer instruction for an AI agent before it is sent.\n"
        "Do not answer the task.\n"
        "Write in the same language as the draft. Never translate it, even if the draft asks for a translation. Keep multilingual drafts multilingual.\n"
        "Preserve the user's intent, entities, file paths, URLs, code blocks, and any leading slash command prefix exactly.\n"
        f"{reference_rule}"
        "Improve the draft by making the goal, scope, constraints, and desired output explicit when they are implied by the draft.\n"
        "For vague quality words such as 'better', 'good-looking', or 'polished', use concrete but generic quality criteria.\n"
        "Do not invent facts, business context, tools, file names, dates, metrics, or user preferences that are not implied.\n"
        "Prefer one concise paragraph or a short bullet list. Keep it under 180 words unless the original draft is longer.\n"
        "Output only the rewritten draft, with no markdown wrapper, explanation, or alternatives."
    )


def _build_user_content(text: str) -> str:
    return f"Rewrite this draft in its original language. Preserve its intent.\n<draft>\n{text}\n</draft>"


@router.post(
    "/input-polish",
    response_model=InputPolishResponse,
    summary="Polish Composer Input",
    description="Rewrite a draft message before it is sent. This does not create a thread run or persist any message.",
)
@require_permission("runs", "create")
async def polish_input(
    body: InputPolishRequest,
    request: Request,
    config: AppConfig = Depends(get_config),
) -> InputPolishResponse:
    if not config.input_polish.enabled:
        raise HTTPException(status_code=404, detail="Input polishing is disabled")

    # Validate the same normalized view of the input that we send to the model,
    # so the user-facing length boundary and the model input cannot disagree
    # (e.g. a padded draft passing the check but arriving with stray whitespace).
    text = body.text.strip()
    if not text:
        raise HTTPException(status_code=400, detail="Input text is required")

    max_chars = config.input_polish.max_chars
    if len(text) > max_chars:
        raise HTTPException(status_code=400, detail=f"Input text exceeds {max_chars} characters")

    model_name = config.input_polish.model_name
    user = await get_current_user_from_request(request)
    await asyncio.to_thread(
        authorize_model_use,
        user,
        model_name,
        is_internal=_is_internal_caller(request, user),
        app_config=config,
    )
    references = Counter(_REFERENCE.findall(text))
    try:
        async with thread_model_policy(request, body.thread_id, project_id=body.project_id):
            result = await run_oneshot_llm_detailed(
                system_instruction=_build_system_instruction(has_references=bool(references)),
                user_content=_build_user_content(text),
                run_name="input_polish",
                app_config=config,
                model_name=model_name,
                thread_id=body.thread_id,
            )
        rewritten = _clean_rewritten_text(result.text)
    except HTTPException:
        raise
    except ModelDataPolicyError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None
    except Exception as exc:
        logger.exception("Failed to polish input: thread_id=%s err=%s", body.thread_id, exc)
        raise HTTPException(status_code=503, detail="Failed to polish input") from exc

    if _is_length_capped(result.message):
        logger.warning("Input polish response was length-capped: thread_id=%s", body.thread_id)
        raise HTTPException(status_code=503, detail="Failed to polish input")

    if not rewritten:
        raise HTTPException(status_code=503, detail="Failed to polish input")

    if Counter(_REFERENCE.findall(rewritten)) != references:
        return InputPolishResponse(rewritten_text=text, changed=False)

    return InputPolishResponse(
        rewritten_text=rewritten,
        changed=rewritten != text,
    )
