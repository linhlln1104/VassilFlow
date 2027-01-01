"""The files that an owner's thread holds, and those that an agent deleted, for the side panel's Files tab.

Names, sizes and times only. A file's content comes from the artifact route,
which checks the path again.
"""

import asyncio
import logging
from pathlib import Path as FilePath
from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Request
from pydantic import BaseModel, Field

from app.gateway.authz import require_permission
from app.gateway.internal_auth import get_trusted_internal_owner_user_id
from app.gateway.persistent_writes import run_drained_write
from app.gateway.routers.artifacts import reserve_artifact_write
from vassilflow.config.paths import VIRTUAL_PATH_PREFIX, get_paths, make_safe_user_id
from vassilflow.runtime import ConflictError
from vassilflow.runtime.user_context import get_effective_user_id
from vassilflow.sandbox.deleted_files import list_deleted, restore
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


class DeletedFile(BaseModel):
    id: str
    path: str
    size: int
    deleted_at: float = Field(description="Seconds since the epoch")


class DeletedFileList(BaseModel):
    files: list[DeletedFile]


class RestoredFile(BaseModel):
    path: str


def _user_id(request: Request) -> str:
    raw_owner = get_trusted_internal_owner_user_id(request)
    return make_safe_user_id(raw_owner) if raw_owner else get_effective_user_id()


def _user_data(thread_id: str, user_id: str) -> FilePath:
    return get_paths().sandbox_user_data_dir(thread_id, user_id=user_id)


def _list_deleted(thread_id: str, user_id: str) -> list[dict[str, object]]:
    return list_deleted(_user_data(thread_id, user_id))


def _restore(thread_id: str, user_id: str, file_id: str) -> str:
    return restore(_user_data(thread_id, user_id), file_id)


def _list(thread_id: str, user_id: str) -> tuple[list[dict[str, object]], bool]:
    return list_workspace_files(build_thread_workspace_roots(thread_id, user_id=user_id), limit=MAX_FILES)


@router.get("/{thread_id}/files", response_model=ThreadFileList)
@require_permission("threads", "read", owner_check=True)
async def list_thread_files(thread_id: ThreadId, request: Request) -> ThreadFileList:
    """List the thread's workspace and outputs, without tool caches and installed packages."""
    user_id = _user_id(request)
    try:
        files, truncated = await asyncio.to_thread(_list, thread_id, user_id)
    except OSError as error:
        logger.warning("Could not list files of thread %s: %s", thread_id, type(error).__name__)
        raise HTTPException(status_code=500, detail="Could not list the files of this conversation.") from error
    return ThreadFileList(files=files, truncated=truncated)


def _in_thread(file: dict[str, object]) -> dict[str, object]:
    return {**file, "path": f"{VIRTUAL_PATH_PREFIX}/{file['path']}"}


@router.get("/{thread_id}/deleted-files", response_model=DeletedFileList)
@require_permission("threads", "read", owner_check=True)
async def list_deleted_thread_files(thread_id: ThreadId, request: Request) -> DeletedFileList:
    """List what an agent deleted in this thread, newest first."""
    try:
        files = await asyncio.to_thread(_list_deleted, thread_id, _user_id(request))
    except OSError as error:
        logger.warning("Could not list deleted files of thread %s: %s", thread_id, type(error).__name__)
        raise HTTPException(status_code=500, detail="Could not list the deleted files of this conversation.") from error
    return DeletedFileList(files=[DeletedFile.model_validate(_in_thread(file)) for file in files])


@router.post("/{thread_id}/deleted-files/{file_id}/restore", response_model=RestoredFile)
@require_permission("threads", "write", owner_check=True, require_existing=True)
async def restore_thread_file(thread_id: ThreadId, file_id: Annotated[str, Path(pattern=r"^\d{13}-[0-9a-f]{8}$")], request: Request) -> RestoredFile:
    """Put a deleted file back where it was. A newer file of that name stays."""
    user_id = _user_id(request)
    try:
        # A run that works in the thread now must not see a file appear under its hands.
        async with reserve_artifact_write(request, thread_id, user_id=user_id):
            path = await run_drained_write("restore deleted file", _restore, (OSError,), thread_id, user_id, file_id)
    except ConflictError as error:
        raise HTTPException(status_code=409, detail={"code": "run_in_flight", "message": "The agent is working in this conversation. Restore the file when it is done."}) from error
    except FileExistsError as error:
        raise HTTPException(status_code=409, detail={"code": "name_taken", "message": "Another file has this name now. Rename or delete it first."}) from error
    except FileNotFoundError as error:
        raise HTTPException(status_code=404, detail="Deleted file not found") from error
    except OSError as error:
        logger.warning("Could not restore a file of thread %s: %s", thread_id, type(error).__name__)
        raise HTTPException(status_code=500, detail="Could not restore the file.") from error
    return RestoredFile(path=f"{VIRTUAL_PATH_PREFIX}/{path}")
