"""``GET /api/threads/{thread_id}/files``: the files that an owner's thread holds, for the side panel's tree.

Names, sizes and times only. A file's content comes from the artifact route,
which checks the path again.
"""

import asyncio
import logging

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app.gateway.authz import require_permission
from app.gateway.internal_auth import get_trusted_internal_owner_user_id
from vassilflow.config.paths import make_safe_user_id
from vassilflow.runtime.user_context import get_effective_user_id
from vassilflow.utils.thread_id import ThreadId
from vassilflow.workspace_changes import build_thread_workspace_roots, list_workspace_files

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/threads", tags=["thread-files"])

MAX_FILES = 2000


class ThreadFile(BaseModel):
    path: str
    size: int
    modified: float = Field(description="Seconds since the epoch")


class ThreadFileList(BaseModel):
    files: list[ThreadFile]
    truncated: bool = Field(description=f"More than {MAX_FILES} files; the rest are left out")


def _list(thread_id: str, user_id: str) -> tuple[list[dict[str, object]], bool]:
    return list_workspace_files(build_thread_workspace_roots(thread_id, user_id=user_id), limit=MAX_FILES)


@router.get("/{thread_id}/files", response_model=ThreadFileList)
@require_permission("threads", "read", owner_check=True)
async def list_thread_files(thread_id: ThreadId, request: Request) -> ThreadFileList:
    """List the thread's workspace and outputs, without tool caches and installed packages."""
    raw_owner = get_trusted_internal_owner_user_id(request)
    user_id = make_safe_user_id(raw_owner) if raw_owner else get_effective_user_id()
    try:
        files, truncated = await asyncio.to_thread(_list, thread_id, user_id)
    except OSError as error:
        logger.warning("Could not list files of thread %s: %s", thread_id, type(error).__name__)
        raise HTTPException(status_code=500, detail="Could not list the files of this conversation.") from error
    return ThreadFileList(files=files, truncated=truncated)
