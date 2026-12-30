"""``/api/threads/{thread_id}/preview``: run a program that a thread holds, look at it and use it.

The program runs offline in the operator's ``project_checks`` environment and
its pages open in a browser on the server. The caller gets pictures of them and
sends mouse and keyboard events, so no code of the program reaches their
browser. A user has one run at a time.
"""

import asyncio
import json
import logging
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Request, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field

from app.gateway import stream_auth
from app.gateway.authz import Permissions, require_permission
from vassilflow.community.browser_automation.session import browser_multi_worker_error
from vassilflow.config import get_app_config
from vassilflow.config.paths import get_paths
from vassilflow.projects.context import pinned_checks
from vassilflow.sandbox.project_checks import Site, _capture, list_sites
from vassilflow.sandbox.project_page_tool import page_browser
from vassilflow.sandbox.project_preview import previews
from vassilflow.sandbox.project_runner import CapacityError
from vassilflow.sandbox.project_tools import check_image
from vassilflow.sandbox.security import uses_local_sandbox_provider
from vassilflow.utils.thread_id import ThreadId
from vassilflow.workspace_changes.scanner import list_workspace_files
from vassilflow.workspace_changes.types import WorkspaceRoot

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/threads", tags=["project-preview"])

_MAX_EVENT = 100_000
_MAX_FILES = 2000

Lack = Literal["environment", "browser", "files", "workers"]


class PreviewProgram(BaseModel):
    folder: str = Field(description="Such as `workspace/shop`")
    entry: str = Field(description="`module:app`, or `static` for plain pages")


class PreviewRun(BaseModel):
    id: str
    thread_id: str
    folder: str
    entry: str
    state: Literal["starting", "running", "ended"]
    reason: str | None = Field(description="Why it ended: stopped, replaced, idle, exited, start, slow, too_large, files, browser or failed")
    path: str
    title: str


class PreviewStatus(BaseModel):
    lacks: Lack | None = Field(description="What this server needs before it can run a program; null when it can")
    programs: list[PreviewProgram]
    run: PreviewRun | None = Field(description="The caller's current or last run, which may belong to another thread")
    outdated: bool = Field(description="The program's files changed since the run of this thread took its copy")


class PreviewOutput(BaseModel):
    log: str
    errors: list[str] = Field(description="Errors of the program's pages")


async def _environment(request: Request, thread_id: str, user_id: str) -> tuple[Lack | None, str, str, str | None]:
    """What is missing, or the image, the browser and the entry that the project names."""
    config = await asyncio.to_thread(get_app_config)
    if browser_multi_worker_error() is not None:
        return "workers", "", "", None
    if not uses_local_sandbox_provider(config):
        return "files", "", "", None
    thread = await request.app.state.thread_store.get(thread_id, user_id=user_id) or {}
    project = await request.app.state.project_repo.get(thread["project_id"], user_id=user_id) if thread.get("project_id") else None
    checks = pinned_checks(project) if project else None
    image = check_image(project["id"], user_id, config, checks) if project else None
    if image is None and config.project_checks.environments:
        # The owner asks for this one run with their own click, so a project's switch for unasked runs does not matter.
        image = config.project_checks.environments[0].image_id
    channel = page_browser(config)
    lack: Lack | None = "environment" if image is None else "browser" if channel is None else None
    return lack, image or "", channel or "", (checks or {}).get("entry")


async def _sites(thread_id: str, user_id: str, entry: str | None) -> list[Site]:
    home = get_paths().sandbox_user_data_dir(thread_id, user_id=user_id)
    return await asyncio.to_thread(list_sites, home, entry)


def _files(folder: str, thread_id: str, user_id: str) -> list[dict[str, object]]:
    path = get_paths().sandbox_user_data_dir(thread_id, user_id=user_id) / folder
    return list_workspace_files([WorkspaceRoot(name="program", virtual_prefix="", host_path=path)], limit=_MAX_FILES)[0]


@router.get("/{thread_id}/preview", response_model=PreviewStatus)
@require_permission("threads", "read", owner_check=True)
async def get_preview(thread_id: ThreadId, request: Request) -> PreviewStatus:
    """What of this thread can run, and what runs now."""
    user_id = str(request.state.auth.user.id)
    lack, _, _, entry = await _environment(request, thread_id, user_id)
    run = previews.of(user_id)
    runs_here = run is not None and run.thread_id == thread_id and run.state != "ended"
    try:
        sites = [] if lack else await _sites(thread_id, user_id, entry)
        outdated = runs_here and await asyncio.to_thread(_files, run.site.folder, thread_id, user_id) != run.files
    except OSError as error:
        logger.warning("Could not look for programs in thread %s: %s", thread_id, type(error).__name__)
        raise HTTPException(status_code=500, detail="Could not read the files of this conversation.") from error
    return PreviewStatus(lacks=lack, programs=[PreviewProgram(folder=site.folder, entry=site.entry) for site in sites], run=PreviewRun(**run.status()) if run else None, outdated=outdated)


@router.post("/{thread_id}/preview", response_model=PreviewRun)
@require_permission("threads", "write", owner_check=True, require_existing=True)
async def start_preview(thread_id: ThreadId, request: Request, body: PreviewProgram | None = None) -> PreviewRun:
    """Start a copy of a program as its files are now. The caller's run before it ends."""
    user_id = str(request.state.auth.user.id)
    lack, image, channel, entry = await _environment(request, thread_id, user_id)
    if lack:
        raise HTTPException(status_code=409, detail="This server cannot run programs.")
    # Only what the server finds itself can start; the request picks one of them.
    try:
        sites = await _sites(thread_id, user_id, entry)
    except OSError as error:
        raise HTTPException(status_code=500, detail="Could not read the files of this conversation.") from error
    site = next((site for site in sites if body is None or (site.folder, site.entry) == (body.folder, body.entry)), None)
    if site is None:
        raise HTTPException(status_code=404, detail="This program is not there any more.")
    home = get_paths().sandbox_user_data_dir(thread_id, user_id=user_id)
    files = await asyncio.to_thread(_files, site.folder, thread_id, user_id)
    try:
        run = previews.start(user_id, thread_id, site, image=image, channel=channel, capture=lambda: _capture(home, site.folder))
    except CapacityError as error:
        raise HTTPException(status_code=429, detail="Too many programs run on this server. Try again later.") from error
    run.files = files
    return PreviewRun(**run.status())


@router.get("/{thread_id}/preview/output", response_model=PreviewOutput)
@require_permission("threads", "read", owner_check=True)
async def get_preview_output(thread_id: ThreadId, request: Request) -> PreviewOutput:
    run = previews.of(str(request.state.auth.user.id))
    if run is None or run.thread_id != thread_id:
        return PreviewOutput(log="", errors=[])
    log, errors = await asyncio.to_thread(run.output)
    return PreviewOutput(log=log, errors=errors)


@router.delete("/{thread_id}/preview", status_code=204)
@require_permission("threads", "write", owner_check=True)
async def stop_preview(thread_id: ThreadId, request: Request) -> None:
    """End this thread's run. Nothing happens when another thread's program runs."""
    run = previews.of(str(request.state.auth.user.id))
    if run is not None and run.thread_id == thread_id:
        run.stop()


@router.websocket("/{thread_id}/preview/stream")
async def preview_stream(websocket: WebSocket, thread_id: ThreadId) -> None:
    """Pictures of the page as binary JPEG and news as JSON one way; what the owner does on the page the other way.

    ``run`` names the run, so that a page left open does not show the next one.
    """
    user = await stream_auth.authorize_owned_thread_stream(websocket, thread_id, required_permission=Permissions.THREADS_WRITE)
    if user is None:
        return
    run = previews.of(str(user.id))
    if run is None or run.thread_id != thread_id or run.id != websocket.query_params.get("run"):
        await websocket.close(code=4404)
        return
    await websocket.accept()
    loop = asyncio.get_running_loop()
    news: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=200)
    picture: bytes | None = None
    something = asyncio.Event()

    def show(message: bytes | dict[str, Any]) -> None:
        nonlocal picture
        if isinstance(message, bytes):
            # A slow connection skips pictures; it always gets the newest one.
            picture = message
        elif not news.full():
            news.put_nowait(message)
        something.set()

    def hand_over(message: bytes | dict[str, Any]) -> None:
        try:
            loop.call_soon_threadsafe(show, message)
        except RuntimeError:
            pass

    async def send() -> None:
        nonlocal picture
        while True:
            await something.wait()
            something.clear()
            while not news.empty():
                message = news.get_nowait()
                await websocket.send_text(json.dumps(message))
                if message.get("type") == "state" and message.get("state") == "ended":
                    await websocket.close(code=1000)
                    return
            if picture is not None:
                data, picture = picture, None
                await websocket.send_bytes(data)

    async def receive() -> None:
        while True:
            raw = await websocket.receive_text()
            if len(raw) > _MAX_EVENT:
                continue
            try:
                event = json.loads(raw)
            except (ValueError, RecursionError):
                continue
            if isinstance(event, dict):
                run.send(event)

    leave = run.watch(hand_over)
    tasks = [asyncio.create_task(send()), asyncio.create_task(receive())]
    try:
        done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            error = task.exception()
            if error is not None and not isinstance(error, (WebSocketDisconnect, RuntimeError)):
                logger.warning("A preview's stream broke off: %s", type(error).__name__)
    finally:
        leave()
        for task in tasks:
            task.cancel()
